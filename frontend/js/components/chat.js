// Interactive Receptionist Assistant chat drawer with human-in-the-loop confirmation.

import { api } from '../api.js?v=20261229a';
import { store } from '../state.js?v=20261229a';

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
    this.micBtn = document.getElementById('voice-mic-btn');
    this.autoSpeakBtn = document.getElementById('voice-autospeak-btn');
    this.autoSpeakLabel = document.getElementById('voice-autospeak-label');
    this.voiceSelect = document.getElementById('voice-select');
    this.stopAudioBtn = document.getElementById('voice-stop-btn');
    this.voiceStatusBar = document.getElementById('voice-status-bar');

    this.isSending = false;
    this.isRecording = false;
    this.mediaRecorder = null;
    this.audioChunks = [];
    this.mediaStream = null;
    this.currentAudio = null;
    this.currentAudioUrl = null;
    this.autoSpeak = localStorage.getItem('pms_voice_autospeak') !== 'false';
    this.selectedVoice = localStorage.getItem('pms_voice_id') || 'af_heart';

    this.initEventListeners();
    this.initVoiceControls();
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

        const speakBtnHtml = !isUser
          ? `<button type="button" class="speak-msg-btn" data-msg-id="${this.escapeHtml(msg.id)}" aria-label="Play message aloud">Listen</button>`
          : '';

        return `
          <div class="chat-bubble ${bubbleClass}">
            <div class="bubble-text">${this.formatText(msg.text)}</div>
            ${toolsHtml}
            <div class="bubble-meta" style="justify-content: ${isUser ? 'flex-end' : 'space-between'}; align-items: center;">
              <span>${this.escapeHtml(msg.timestamp || '')}</span>
              ${speakBtnHtml}
            </div>
          </div>
        `;
      })
      .join('');

    const approvalHtml = pendingApproval ? this.renderApprovalCard(pendingApproval) : '';

    this.container.innerHTML = html + approvalHtml;
    this.scrollToBottom();

    this.container.querySelectorAll('.speak-msg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const targetMsg = messages.find((m) => String(m.id) === String(btn.dataset.msgId));
        if (targetMsg && targetMsg.text) {
          this.speakText(targetMsg.text);
        }
      });
    });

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

      const replyText = res.reply || `Decision recorded: ${decision}`;
      store.addChatMessage({
        sender: 'agent',
        text: replyText,
        toolsCalled: res.tools_called || [],
      });
      if (this.autoSpeak && replyText) {
        this.speakText(replyText);
      }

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

      if (this.autoSpeak && response.reply) {
        this.speakText(response.reply);
      }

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

  // ── Local Voice (Whisper STT + Kokoro-82M TTS) ────────────────────────────

  initVoiceControls() {
    this.syncAutoSpeakUi();

    if (this.voiceSelect) {
      this.voiceSelect.value = this.selectedVoice;
      this.voiceSelect.addEventListener('change', (e) => {
        this.selectedVoice = e.target.value;
        localStorage.setItem('pms_voice_id', this.selectedVoice);
      });
    }

    this.autoSpeakBtn?.addEventListener('click', () => {
      this.autoSpeak = !this.autoSpeak;
      localStorage.setItem('pms_voice_autospeak', this.autoSpeak ? 'true' : 'false');
      this.syncAutoSpeakUi();
      if (!this.autoSpeak) {
        this.stopSpeaking();
      }
    });

    this.stopAudioBtn?.addEventListener('click', () => {
      this.stopSpeaking();
    });

    this.micBtn?.addEventListener('click', () => {
      if (this.isRecording) {
        this.stopRecording();
      } else {
        this.startRecording();
      }
    });
  }

  syncAutoSpeakUi() {
    if (!this.autoSpeakBtn) return;
    this.autoSpeakBtn.classList.toggle('active', this.autoSpeak);
    this.autoSpeakBtn.setAttribute('aria-pressed', this.autoSpeak ? 'true' : 'false');
    if (this.autoSpeakLabel) {
      this.autoSpeakLabel.textContent = this.autoSpeak ? 'Auto-Speak: On' : 'Auto-Speak: Off';
    }
  }

  setVoiceStatus(message = null) {
    if (!this.voiceStatusBar) return;
    if (!message) {
      this.voiceStatusBar.textContent = '';
      this.voiceStatusBar.hidden = true;
    } else {
      this.voiceStatusBar.textContent = message;
      this.voiceStatusBar.hidden = false;
    }
  }

  async startRecording() {
    if (this.isSending) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      this.app.showToast('Microphone access is not supported in this browser.', 'error');
      return;
    }

    this.stopSpeaking();

    try {
      this.mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/webm')
          ? 'audio/webm'
          : '';

      this.audioChunks = [];
      this.mediaRecorder = mimeType
        ? new MediaRecorder(this.mediaStream, { mimeType })
        : new MediaRecorder(this.mediaStream);

      this.mediaRecorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          this.audioChunks.push(event.data);
        }
      };

      this.mediaRecorder.onstop = async () => {
        const blobType = this.mediaRecorder?.mimeType || 'audio/webm';
        const audioBlob = new Blob(this.audioChunks, { type: blobType });
        this.cleanupMediaStream();
        await this.transcribeAndSend(audioBlob, blobType);
      };

      this.mediaRecorder.start();
      this.isRecording = true;
      this.micBtn?.classList.add('recording');
      this.micBtn?.setAttribute('aria-pressed', 'true');
      this.micBtn?.setAttribute('aria-label', 'Stop voice recording');
      this.setVoiceStatus('Listening... click the microphone button again to send.');
    } catch (err) {
      this.cleanupMediaStream();
      this.app.showToast(`Microphone error: ${err.message || 'Permission denied'}`, 'error');
    }
  }

  stopRecording() {
    if (!this.isRecording || !this.mediaRecorder) return;
    this.isRecording = false;
    this.micBtn?.classList.remove('recording');
    this.micBtn?.setAttribute('aria-pressed', 'false');
    this.micBtn?.setAttribute('aria-label', 'Start voice recording');
    this.setVoiceStatus('Transcribing speech with local Whisper...');
    try {
      this.mediaRecorder.stop();
    } catch (_) {
      this.cleanupMediaStream();
      this.setVoiceStatus(null);
    }
  }

  cleanupMediaStream() {
    if (this.mediaStream) {
      this.mediaStream.getTracks().forEach((track) => track.stop());
      this.mediaStream = null;
    }
  }

  async transcribeAndSend(audioBlob, mimeType) {
    if (!audioBlob || audioBlob.size < 200) {
      this.setVoiceStatus(null);
      this.app.showToast('Recording was too short. Please try speaking again.', 'info');
      return;
    }

    try {
      if (this.micBtn) this.micBtn.disabled = true;
      const ext = mimeType.includes('ogg') ? 'ogg' : mimeType.includes('mp4') ? 'm4a' : 'webm';
      const result = await api.transcribeAudio(audioBlob, `voice.${ext}`);
      const transcript = (result?.text || '').trim();

      this.setVoiceStatus(null);

      if (!transcript) {
        this.app.showToast('No speech detected. Please speak clearly and try again.', 'info');
        return;
      }

      await this.handleSendMessage(transcript);
    } catch (err) {
      this.setVoiceStatus(null);
      this.app.showToast(err.message || 'Speech transcription failed.', 'error');
    } finally {
      if (this.micBtn) this.micBtn.disabled = false;
    }
  }

  async speakText(text) {
    if (!text || !text.trim()) return;
    this.stopSpeaking();

    try {
      this.setVoiceStatus('Synthesizing voice with Kokoro-82M...');
      const wavBlob = await api.synthesizeSpeech(text, this.selectedVoice, 1.0);
      this.currentAudioUrl = URL.createObjectURL(wavBlob);
      this.currentAudio = new Audio(this.currentAudioUrl);

      if (this.stopAudioBtn) this.stopAudioBtn.hidden = false;
      this.setVoiceStatus('Speaking...');

      this.currentAudio.onended = () => {
        this.stopSpeaking();
      };
      this.currentAudio.onerror = () => {
        this.stopSpeaking();
      };

      await this.currentAudio.play();
    } catch (err) {
      this.stopSpeaking();
      this.app.showToast(`Voice playback error: ${err.message}`, 'error');
    }
  }

  stopSpeaking() {
    if (this.currentAudio) {
      try {
        this.currentAudio.pause();
        this.currentAudio.currentTime = 0;
      } catch (_) {
        // ignore pause errors
      }
      this.currentAudio = null;
    }
    if (this.currentAudioUrl) {
      URL.revokeObjectURL(this.currentAudioUrl);
      this.currentAudioUrl = null;
    }
    if (this.stopAudioBtn) this.stopAudioBtn.hidden = true;
    if (!this.isRecording) {
      this.setVoiceStatus(null);
    }
  }
}
