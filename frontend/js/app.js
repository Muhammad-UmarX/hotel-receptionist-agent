// Main PMS controller wiring navigation, calendar controls, theme toggle, modals, and data sync.

import { api } from './api.js?v=20261215d';
import { store } from './state.js?v=20261215d';
import { PmsRenderer } from './components/pms.js?v=20261215d';
import { ChatComponent } from './components/chat.js?v=20261215d';

const PAGE_TITLES = {
  'page-dashboard': 'Hotel Management Dashboard',
  'page-rooms': 'Room Inventory & Status',
  'page-bookings': 'Bookings & Front Desk Ledger',
  'page-rates': 'Stay Rate Calculator & Hotel Policies',
};

class HotelPmsApp {
  constructor() {
    this.pmsRenderer = null;
    this.chatComponent = null;
    this.pendingModalAction = null;
  }

  async init() {
    this.applyTheme(store.getState().theme);

    this.pmsRenderer = new PmsRenderer(this);
    this.chatComponent = new ChatComponent(this);

    this.initSidebarAndNavigation();
    this.initCalendarControls();
    this.initFilterControls();
    this.initCalculatorEvents();
    this.initRoleSelector();
    this.initThemeToggle();
    this.initDrawerControls();
    this.initConfirmationModal();

    store.subscribe((nextState) => {
      this.pmsRenderer.renderKpis(nextState);
      this.pmsRenderer.renderDashboardCalendarAndOverview(nextState);
      this.pmsRenderer.renderRoomsGrid(nextState);
      this.pmsRenderer.renderReservationsTable(nextState);
      this.chatComponent.render(nextState.chatMessages, nextState.pendingApproval);
    });

    // Initial render in loading state
    store.setState({ isLoading: true });

    try {
      const currentRole = store.getState().currentRole;
      await api.authenticate(currentRole);
      await this.refreshData();
    } catch (err) {
      store.setState({ isLoading: false, loadError: err.message || 'Initial connection failed' });
      this.showToast(`Connection error: ${err.message}`, 'error');
    }
  }

  initSidebarAndNavigation() {
    const sidebar = document.getElementById('app-sidebar');
    const toggleBtn = document.getElementById('sidebar-toggle-btn');
    const navItems = document.querySelectorAll('.nav-item[data-page]');

    toggleBtn?.addEventListener('click', () => {
      const isExpanded = sidebar?.classList.toggle('expanded');
      toggleBtn.setAttribute('aria-expanded', isExpanded ? 'true' : 'false');
    });

    navItems.forEach((btn) => {
      btn.addEventListener('click', () => {
        const targetPage = btn.dataset.page;
        if (targetPage) {
          this.switchPage(targetPage);
          if (window.innerWidth <= 640 && sidebar?.classList.contains('expanded')) {
            sidebar.classList.remove('expanded');
            toggleBtn?.setAttribute('aria-expanded', 'false');
          }
        }
      });
    });

    document.getElementById('refresh-btn')?.addEventListener('click', async () => {
      await this.refreshData();
      this.showToast('Hotel data synchronized with MySQL.', 'info');
    });
  }

  switchPage(pageId) {
    const navItems = document.querySelectorAll('.nav-item[data-page]');
    const pages = document.querySelectorAll('.page-view');
    const heading = document.getElementById('current-page-heading');

    navItems.forEach((item) => {
      const isMatch = item.dataset.page === pageId;
      item.classList.toggle('active', isMatch);
      if (isMatch) {
        item.setAttribute('aria-current', 'page');
      } else {
        item.removeAttribute('aria-current');
      }
    });

    pages.forEach((page) => {
      page.classList.toggle('active', page.id === pageId);
    });

    if (heading && PAGE_TITLES[pageId]) {
      heading.textContent = PAGE_TITLES[pageId];
    }
  }

  initCalendarControls() {
    document.getElementById('cal-prev-btn')?.addEventListener('click', () => {
      let { calendarYear, calendarMonth } = store.getState();
      calendarMonth -= 1;
      if (calendarMonth < 0) {
        calendarMonth = 11;
        calendarYear -= 1;
      }
      store.setState({ calendarYear, calendarMonth });
    });

    document.getElementById('cal-next-btn')?.addEventListener('click', () => {
      let { calendarYear, calendarMonth } = store.getState();
      calendarMonth += 1;
      if (calendarMonth > 11) {
        calendarMonth = 0;
        calendarYear += 1;
      }
      store.setState({ calendarYear, calendarMonth });
    });

    document.getElementById('cal-today-btn')?.addEventListener('click', () => {
      const now = new Date();
      store.setState({
        calendarYear: now.getFullYear(),
        calendarMonth: now.getMonth(),
        selectedDate: null,
      });
    });
  }

  initFilterControls() {
    document.getElementById('filter-room-status')?.addEventListener('change', (e) => {
      store.setFilters({ roomStatus: e.target.value });
    });

    document.getElementById('filter-room-type')?.addEventListener('change', (e) => {
      store.setFilters({ roomType: e.target.value });
    });

    document.getElementById('search-rooms-input')?.addEventListener('input', (e) => {
      store.setFilters({ roomSearch: e.target.value });
    });

    document.getElementById('filter-res-status')?.addEventListener('change', (e) => {
      store.setFilters({ reservationStatus: e.target.value });
    });

    document.getElementById('filter-res-room-type')?.addEventListener('change', (e) => {
      store.setFilters({ reservationRoomType: e.target.value });
    });

    document.getElementById('search-bookings-input')?.addEventListener('input', (e) => {
      store.setFilters({ reservationSearch: e.target.value });
    });
  }

  resetRoomFilters() {
    const s1 = document.getElementById('filter-room-status');
    const s2 = document.getElementById('filter-room-type');
    const s3 = document.getElementById('search-rooms-input');
    if (s1) s1.value = '';
    if (s2) s2.value = '';
    if (s3) s3.value = '';
    store.setFilters({ roomStatus: '', roomType: '', roomSearch: '' });
  }

  resetBookingFilters() {
    const b1 = document.getElementById('filter-res-status');
    const b2 = document.getElementById('filter-res-room-type');
    const b3 = document.getElementById('search-bookings-input');
    if (b1) b1.value = '';
    if (b2) b2.value = '';
    if (b3) b3.value = '';
    store.setFilters({ reservationStatus: '', reservationRoomType: '', reservationSearch: '' });
  }

  initCalculatorEvents() {
    const calcBtn = document.getElementById('calculate-rates-btn');
    const checkInInput = document.getElementById('calc-checkin');
    const checkOutInput = document.getElementById('calc-checkout');
    const guestsInput = document.getElementById('calc-guests');
    const typeSelect = document.getElementById('calc-room-type');
    const resultsContainer = document.getElementById('calc-results-container');

    const today = new Date();
    const tomorrow = new Date(today);
    tomorrow.setDate(today.getDate() + 1);
    const threeDaysOut = new Date(today);
    threeDaysOut.setDate(today.getDate() + 3);

    if (checkInInput) checkInInput.value = tomorrow.toISOString().split('T')[0];
    if (checkOutInput) checkOutInput.value = threeDaysOut.toISOString().split('T')[0];

    calcBtn?.addEventListener('click', async () => {
      const ci = checkInInput?.value;
      const co = checkOutInput?.value;
      const guests = parseInt(guestsInput?.value || '2', 10);
      const roomType = typeSelect?.value || null;

      if (!ci || !co || ci >= co) {
        this.showToast('Check-out date must be after check-in date.', 'error');
        return;
      }

      try {
        calcBtn.textContent = 'Checking Availability...';
        calcBtn.disabled = true;
        if (resultsContainer) {
          resultsContainer.innerHTML = `
            <div class="state-box" style="grid-column: 1 / -1;">
              <h4>Searching available rooms...</h4>
              <p>Calculating nightly rates and taxes for ${ci} to ${co}.</p>
            </div>
          `;
        }

        const quotes = await api.checkAvailability(ci, co, guests, roomType);

        if (!quotes || quotes.length === 0) {
          if (resultsContainer) {
            resultsContainer.innerHTML = `
              <div class="state-box" style="grid-column: 1 / -1;">
                <h4>No rooms available for these dates</h4>
                <p>Try selecting a different stay window or lowering the guest count filter.</p>
              </div>
            `;
          }
          return;
        }

        if (resultsContainer) {
          resultsContainer.innerHTML = quotes
            .map(
              (q) => `
              <article class="quote-card">
                <div>
                  <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                    <span class="status-badge badge-available">Room ${q.room_no}</span>
                    <span style="font-size: 0.78rem; font-weight: 600; color: var(--text-secondary);">${q.room_type.replace('_', ' ')}</span>
                  </div>
                  <div style="font-size: 0.82rem; color: var(--text-muted); margin-bottom: 10px;">
                    ${q.stay_duration_nights} Nights &bull; Floor ${q.floor} &bull; Up to ${q.max_occupancy} Guests
                  </div>
                  <div style="font-size: 0.8rem; color: var(--text-secondary); line-height: 1.5;">
                    <div>Nightly Base: <strong>$${q.base_rate}</strong></div>
                    <div>Room Subtotal: <strong>$${q.subtotal_room_cost}</strong></div>
                    <div>10% Tax: <strong>$${q.taxes_and_fees}</strong></div>
                  </div>
                </div>
                <div>
                  <div style="font-family: var(--font-display); font-size: 1.2rem; font-weight: 700; color: var(--text-primary); margin-bottom: 8px;">
                    $${parseFloat(q.total_estimated_cost).toFixed(2)} HKD
                  </div>
                  <button
                    type="button"
                    class="btn btn-primary btn-compact book-quote-btn"
                    style="width: 100%;"
                    data-room-no="${q.room_no}"
                    data-in="${ci}"
                    data-out="${co}"
                    data-guests="${guests}"
                  >
                    Book Room ${q.room_no} via Assistant
                  </button>
                </div>
              </article>
            `
            )
            .join('');

          resultsContainer.querySelectorAll('.book-quote-btn').forEach((btn) => {
            btn.addEventListener('click', (e) => {
              const { roomNo, in: rIn, out: rOut, guests: rGuests } = e.currentTarget.dataset;
              this.openChatAndSend(
                `Book Room ${roomNo} for ${rGuests} guests from ${rIn} to ${rOut}.`
              );
            });
          });
        }
      } catch (err) {
        if (resultsContainer) {
          resultsContainer.innerHTML = `
            <div class="state-box" style="grid-column: 1 / -1;">
              <h4>Availability check failed</h4>
              <p>${err.message}</p>
            </div>
          `;
        }
        this.showToast(err.message || 'Availability check failed', 'error');
      } finally {
        calcBtn.textContent = 'Check Availability & Calculate Quote';
        calcBtn.disabled = false;
      }
    });
  }

  initRoleSelector() {
    const select = document.getElementById('role-select');
    if (!select) return;

    select.value = store.getState().currentRole;

    select.addEventListener('change', async (e) => {
      const newRole = e.target.value;
      try {
        await api.authenticate(newRole);
        store.setState({ currentRole: newRole });
        await this.refreshData();
        this.showToast(`Switched active role to ${newRole.toUpperCase()}.`, 'success');
      } catch (err) {
        this.showToast(`Role switch failed: ${err.message}`, 'error');
      }
    });
  }

  initThemeToggle() {
    const btn = document.getElementById('theme-toggle-btn');
    btn?.addEventListener('click', () => {
      const nextTheme = store.getState().theme === 'dark' ? 'light' : 'dark';
      this.applyTheme(nextTheme);
      store.setState({ theme: nextTheme });
    });
  }

  applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('pms_theme', theme);
    const labelEl = document.getElementById('theme-toggle-label');
    if (labelEl) {
      labelEl.textContent = theme === 'dark' ? 'Light Mode' : 'Dark Mode';
    }
  }

  initDrawerControls() {
    const toggleBtn = document.getElementById('toggle-chat-btn');
    const closeBtn = document.getElementById('close-drawer-btn');
    const drawer = document.getElementById('ai-chat-drawer');
    const shell = document.querySelector('.workspace-shell');

    const setDrawerOpen = (isOpen) => {
      drawer?.classList.toggle('open', isOpen);
      shell?.classList.toggle('drawer-open', isOpen);
      toggleBtn?.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
      if (isOpen) {
        document.getElementById('chat-input-field')?.focus();
      }
    };

    toggleBtn?.addEventListener('click', () => {
      const willOpen = !drawer?.classList.contains('open');
      setDrawerOpen(willOpen);
    });

    closeBtn?.addEventListener('click', () => {
      setDrawerOpen(false);
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        const modal = document.getElementById('confirm-modal-backdrop');
        if (modal?.classList.contains('open')) {
          this.closeConfirmationModal();
        } else if (drawer?.classList.contains('open')) {
          setDrawerOpen(false);
        }
      }
    });
  }

  openChatAndSend(messageText) {
    const drawer = document.getElementById('ai-chat-drawer');
    const shell = document.querySelector('.workspace-shell');
    const toggleBtn = document.getElementById('toggle-chat-btn');
    drawer?.classList.add('open');
    shell?.classList.add('drawer-open');
    toggleBtn?.setAttribute('aria-expanded', 'true');

    this.chatComponent.handleSendMessage(messageText);
  }

  initConfirmationModal() {
    const backdrop = document.getElementById('confirm-modal-backdrop');
    const cancelBtn = document.getElementById('modal-cancel-btn');
    const confirmBtn = document.getElementById('modal-confirm-btn');

    cancelBtn?.addEventListener('click', () => this.closeConfirmationModal());

    backdrop?.addEventListener('click', (e) => {
      if (e.target === backdrop) {
        this.closeConfirmationModal();
      }
    });

    confirmBtn?.addEventListener('click', async () => {
      if (!this.pendingModalAction) return;
      const action = this.pendingModalAction;
      this.closeConfirmationModal();
      try {
        await action();
      } catch (err) {
        this.showToast(err.message || 'Operation failed', 'error');
      }
    });
  }

  openConfirmationModal({ title, message, confirmLabel = 'Confirm', isDanger = false, onConfirm }) {
    const backdrop = document.getElementById('confirm-modal-backdrop');
    const titleEl = document.getElementById('modal-title-text');
    const bodyEl = document.getElementById('modal-body-text');
    const confirmBtn = document.getElementById('modal-confirm-btn');

    if (!backdrop || !titleEl || !bodyEl || !confirmBtn) return;

    titleEl.textContent = title;
    bodyEl.textContent = message;
    confirmBtn.textContent = confirmLabel;
    confirmBtn.className = isDanger ? 'btn btn-danger' : 'btn btn-primary';

    this.pendingModalAction = onConfirm;
    backdrop.classList.add('open');
    confirmBtn.focus();
  }

  closeConfirmationModal() {
    const backdrop = document.getElementById('confirm-modal-backdrop');
    backdrop?.classList.remove('open');
    this.pendingModalAction = null;
  }

  async refreshData(silent = false) {
    try {
      const [rooms, reservations, report] = await Promise.all([
        api.getRooms(),
        api.getReservations(),
        api.getDailyReport().catch(() => null),
      ]);

      store.setState({
        rooms: rooms || [],
        reservations: reservations || [],
        dailyReport: report,
        isLoading: false,
        loadError: null,
      });
    } catch (err) {
      store.setState({
        isLoading: false,
        loadError: err.message || 'Failed to sync hotel data',
      });
      if (!silent) {
        this.showToast(`Sync error: ${err.message}`, 'error');
      }
    }
  }

  showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.textContent = message;

    container.appendChild(toast);
    setTimeout(() => {
      toast.remove();
    }, 4000);
  }
}

window.addEventListener('DOMContentLoaded', () => {
  const app = new HotelPmsApp();
  app.init();
});
