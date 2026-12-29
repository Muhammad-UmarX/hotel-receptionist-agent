// Interactive Receptionist Assistant chat drawer with human-in-the-loop confirmation.

import { api } from '../api.js?v=20261228d';
import { store } from '../state.js?v=20261228d';

const CRITICAL_COMMAND_PATTERN = /\b(book|reserve|cancel|check[\s-]?in|check[\s-]?out|change\s+status|update\s+status|mark\s+room)\b/i;
const READ_ONLY_QUERY_PATTERN = /\b(list|what|which|show|check\s+availab|are\s+there|tell\s+me|how\s+much|policy|policies|hours|wifi|wi-fi)\b/i;

function isCriticalCommand(text) {
  if (!CRITICAL_COMMAND_PATTERN.test(text)) return false;
  if (/^(what|which|list|show|can\s+you\s+check\s+available)/i.test(text.trim()) && !/\b(book|reserve|cancel)\s+room\b/i.test(text)) {
    return false;
  }
  return true;
}

export class ChatComponent {
  constructor(appController) {
    this.app = appController;
    this.container = document.getElementById('chat-messages-container');
    this.input = document.getElementById('chat-input-field');
    this.sendBtn = document.getElementById('chat-send-btn');
    this.isSending = false;

    this.initEventListeners();
  }

  initEventListeners() {
    this.sendBtn?.addEventListener('click', () => this.handleSendMessage());

    this.input?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        this.handleSendMessage();
      }
    });

    document.querySelectorAll('.prompt-chip').forEach((chip) => {
      chip.addEventListener('click', (e) => {
        const promptText = e.currentTarget.dataset.prompt || e.currentTarget.textContent.trim();
        if (this.input) {
          this.input.value = promptText;
          this.handleSendMessage();
        }
      });
    });
  }

  render(messages, pendingApproval = null) {
    if (!this.container) return;

    const html = messages
      .map((msg) => {
        const isUser = msg.sender === 'user';
        const bubbleClass = isUser ? 'bubble-user' : 'bubble-agent';

        const toolsHtml =
          msg.toolsCalled && msg.toolsCalled.length > 0
            ? `<div class="bubble-meta">
                 ${msg.toolsCalled.map((t) => `<span class="tool-tag">Tool: ${this.escapeHtml(t)}</span>`).join('')}
               </div>`
            : '';

        return `
          <div class="chat-bubble ${bubbleClass}">
            <div class="bubble-text">${this.formatText(msg.text)}</div>
            ${toolsHtml}
            <div class="bubble-meta" style="justify-content: ${isUser ? 'flex-end' : 'flex-start'};">
              <span>${this.escapeHtml(msg.timestamp || '')}</span>
            </div>
          </div>
        `;
      })
      .join('');

    const approvalHtml = pendingApproval ? this.renderApprovalCard(pendingApproval) : '';

    this.container.innerHTML = html + approvalHtml;
    this.scrollToBottom();

    if (pendingApproval) {
      this.attachApprovalHandlers(pendingApproval);
    }
  }

  renderApprovalCard(approval) {
    const paramsStr = approval.tool_input
      ? JSON.stringify(approval.tool_input, null, 2)
      : '';

    return `
      <div class="approval-card" id="active-approval-card" role="region" aria-label="Human confirmation required">
        <div class="approval-header">Human Confirmation Required</div>
        <div class="approval-desc">
          ${this.escapeHtml(approval.description || 'Review and confirm this critical hotel operation before it modifies live records.')}
        </div>
        ${
          approval.tool_name
            ? `<div style="font-size: 0.76rem; color: var(--text-secondary); margin-bottom: 6px;">
                 Operation: <code>${this.escapeHtml(approval.tool_name)}</code>
               </div>`
            : ''
        }
        ${paramsStr ? `<div class="approval-params"><pre>${this.escapeHtml(paramsStr)}</pre></div>` : ''}
        <div class="approval-actions">
          <button type="button" class="btn btn-success btn-compact" id="btn-approve-action">Approve &amp; Execute</button>
          <button type="button" class="btn btn-danger btn-compact" id="btn-reject-action">Reject Request</button>
        </div>
      </div>
    `;
  }

  attachApprovalHandlers(approval) {
    const approveBtn = document.getElementById('btn-approve-action');
    const rejectBtn = document.getElementById('btn-reject-action');

    approveBtn?.addEventListener('click', async () => {
      if (approval.isClientPreApproval) {
        store.clearPendingApproval();
        await this.dispatchToBackend(approval.pendingMessageText);
      } else {
        const threadId = store.getState().activeThreadId;
        await this.handleBackendApprovalDecision(threadId, approval.approval_id, 'APPROVE');
      }
    });

    rejectBtn?.addEventListener('click', async () => {
      if (approval.isClientPreApproval) {
        store.clearPendingApproval();
        store.addChatMessage({
          sender: 'agent',
          text: 'Operation cancelled. No changes were made to hotel reservations or room records.',
          toolsCalled: [],
        });
        this.app.showToast('Operation rejected and cancelled.', 'info');
      } else {
        const threadId = store.getState().activeThreadId;
        await this.handleBackendApprovalDecision(threadId, approval.approval_id, 'REJECT');
      }
    });
  }

  async handleBackendApprovalDecision(threadId, approvalId, decision) {
    try {
      this.updateSendButtonState(true);
      store.clearPendingApproval();

      const res = await api.submitApproval(threadId, approvalId, decision);

      store.addChatMessage({
        sender: 'agent',
        text: res.reply || `Decision recorded: ${decision}`,
        toolsCalled: res.tools_called || [],
      });

      this.app.showToast(
        decision === 'APPROVE'
          ? 'Operation confirmed and saved to database.'
          : 'Operation rejected.',
        decision === 'APPROVE' ? 'success' : 'info'
      );

      await this.app.refreshData();
    } catch (err) {
      this.app.showToast(err.message || 'Failed to submit confirmation', 'error');
    } finally {
      this.updateSendButtonState(false);
    }
  }

  async handleSendMessage(customMessage = null) {
    const text = (customMessage || this.input?.value || '').trim();
    if (!text || this.isSending) return;

    if (this.input) this.input.value = '';

    store.addChatMessage({
      sender: 'user',
      text,
      toolsCalled: [],
    });

    const currentRole = store.getState().currentRole;

    // Require human confirmation before executing critical operations in staff roles
    // (Guest role also triggers LangGraph's server-side pending_approval checkpoint).
    if (currentRole !== 'guest' && isCriticalCommand(text) && !READ_ONLY_QUERY_PATTERN.test(text)) {
      store.setPendingApproval({
        isClientPreApproval: true,
        pendingMessageText: text,
        tool_name: 'critical_operation_gate',
        description: `Confirm execution of command: "${text}"`,
        tool_input: { command: text, actor_role: currentRole },
      });
      this.app.showToast('Confirmation required before executing this operation.', 'info');
      return;
    }

    await this.dispatchToBackend(text);
  }

  async dispatchToBackend(text) {
    this.isSending = true;
    this.updateSendButtonState(true);

    const threadId = store.getState().activeThreadId;

    try {
      const response = await api.sendChatMessage(text, threadId);

      store.addChatMessage({
        sender: 'agent',
        text: response.reply,
        toolsCalled: response.tools_called || [],
      });

      if (response.pending_approval) {
        store.setPendingApproval(response.pending_approval);
        this.app.showToast('Critical operation paused for human confirmation.', 'info');
      }

      if (response.tools_called && response.tools_called.length > 0) {
        await this.app.refreshData(true);
      }
    } catch (err) {
      store.addChatMessage({
        sender: 'agent',
        text: `Unable to complete request: ${err.message}`,
        toolsCalled: [],
      });
      this.app.showToast(err.message || 'Assistant request failed', 'error');
    } finally {
      this.isSending = false;
      this.updateSendButtonState(false);
    }
  }

  updateSendButtonState(isLoading) {
    if (!this.sendBtn) return;
    if (isLoading) {
      this.sendBtn.textContent = 'Working...';
      this.sendBtn.disabled = true;
    } else {
      this.sendBtn.textContent = 'Send';
      this.sendBtn.disabled = false;
      this.input?.focus();
    }
  }

  escapeHtml(text) {
    if (!text) return '';
    return String(text)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  formatText(text) {
    if (!text) return '';
    let formatted = this.escapeHtml(text);
    formatted = formatted.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    formatted = formatted.replace(/^\s*[\*\-]\s+(.*)$/gm, '&bull; $1');
    formatted = formatted.replace(/\n/g, '<br/>');
    return formatted;
  }

  scrollToBottom() {
    if (this.container) {
      this.container.scrollTop = this.container.scrollHeight;
    }
  }
}
