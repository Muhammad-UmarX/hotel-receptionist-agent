// Main PMS controller wiring navigation, calendar controls, theme toggle, modals, and data sync.

import { api } from './api.js?v=20261228d';
import { store } from './state.js?v=20261228d';
import { PmsRenderer } from './components/pms.js?v=20261228d';
import { ChatComponent } from './components/chat.js?v=20261228d';

function toLocalIsoDate(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

const PAGE_TITLES = {
  'page-dashboard': 'Dashboard',
  'page-rooms': 'Room Inventory',
  'page-bookings': 'Reservations',
  'page-rates': 'Rates & Policies',
};

const ROLE_META = {
  receptionist: { initials: 'RC', name: 'Receptionist', sub: 'Front Desk Staff' },
  manager: { initials: 'MG', name: 'Hotel Manager', sub: 'Duty Management' },
  guest: { initials: 'GT', name: 'Guest Account', sub: 'Self-Service View' },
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
    this.initGlobalSearch();
    this.initNotifications();
    this.initShiftHeaderAndClock();
    this.initCalendarControls();
    this.initFilterControls();
    this.initCalculatorEvents();
    this.initRoleSelector();
    this.initThemeToggle();
    this.initDrawerControls();
    this.initConfirmationModal();
    this.updateDynamicQuickPrompts();

    store.subscribe((nextState) => {
      this.pmsRenderer.renderKpis(nextState);
      this.pmsRenderer.renderDashboardCalendarAndOverview(nextState);
      this.pmsRenderer.renderRoomsGrid(nextState);
      this.pmsRenderer.renderReservationsTable(nextState);
      this.renderNotifications(nextState);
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
    const shell = document.getElementById('workspace-shell');
    const backdrop = document.getElementById('sidebar-backdrop');
    const toggleBtn = document.getElementById('sidebar-toggle-btn');
    const navItems = document.querySelectorAll('.nav-item[data-page]');

    const closeMobileSidebar = () => {
      sidebar?.classList.remove('expanded');
      backdrop?.classList.remove('open');
      toggleBtn?.setAttribute('aria-expanded', 'false');
    };

    toggleBtn?.addEventListener('click', () => {
      if (window.innerWidth <= 1080) {
        const isExpanded = sidebar?.classList.toggle('expanded');
        backdrop?.classList.toggle('open', Boolean(isExpanded));
        toggleBtn.setAttribute('aria-expanded', isExpanded ? 'true' : 'false');
      } else {
        const isCollapsed = sidebar?.classList.toggle('collapsed');
        shell?.classList.toggle('sidebar-collapsed', Boolean(isCollapsed));
        toggleBtn.setAttribute('aria-expanded', isCollapsed ? 'false' : 'true');
      }
    });

    backdrop?.addEventListener('click', closeMobileSidebar);

    navItems.forEach((btn) => {
      btn.addEventListener('click', () => {
        const targetPage = btn.dataset.page;
        if (targetPage) {
          this.switchPage(targetPage);
          if (window.innerWidth <= 1080 && sidebar?.classList.contains('expanded')) {
            closeMobileSidebar();
          }
        }
      });
    });

    document.getElementById('refresh-btn')?.addEventListener('click', async () => {
      await this.refreshData();
      this.showToast('Hotel data synchronized with MySQL.', 'info');
    });
  }

  initShiftHeaderAndClock() {
    this.updateShiftHeader();
    setInterval(() => this.updateShiftHeader(), 30000);

    document.getElementById('quick-checkin-btn')?.addEventListener('click', () => {
      this.navigateWithFilter('page-bookings', { reservationStatus: 'RESERVED' });
    });

    document.getElementById('quick-booking-btn')?.addEventListener('click', () => {
      this.switchPage('page-rates');
      document.getElementById('calc-checkin')?.focus();
    });
  }

  updateShiftHeader() {
    const now = new Date();
    const hour = now.getHours();
    const greeting = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
    const role = store.getState().currentRole || 'receptionist';
    const meta = ROLE_META[role] || ROLE_META.receptionist;

    const titleEl = document.getElementById('shift-greeting-title');
    const metaEl = document.getElementById('shift-greeting-meta');
    const clockEl = document.getElementById('live-clock-time');
    const avatarEl = document.getElementById('sidebar-role-avatar');
    const nameEl = document.getElementById('sidebar-role-name');
    const subEl = document.getElementById('sidebar-role-sub');
    const drawerSubEl = document.getElementById('drawer-role-subtitle');

    if (titleEl) titleEl.textContent = `${greeting}, ${meta.name}`;
    if (metaEl) {
      const dateStr = now.toLocaleDateString('en-US', {
        weekday: 'long',
        year: 'numeric',
        month: 'long',
        day: 'numeric',
      });
      metaEl.textContent = `${dateStr} \u00B7 Grand Hotel HK`;
    }
    if (clockEl) {
      clockEl.textContent = now.toLocaleTimeString('en-US', {
        hour: '2-digit',
        minute: '2-digit',
      });
    }
    if (avatarEl) avatarEl.textContent = meta.initials;
    if (nameEl) nameEl.textContent = meta.name;
    if (subEl) subEl.textContent = meta.sub;
    if (drawerSubEl) drawerSubEl.textContent = `Private session for ${meta.name}`;
  }

  updateDynamicQuickPrompts() {
    const today = new Date();
    const twoDaysOut = new Date(today);
    twoDaysOut.setDate(today.getDate() + 2);
    const ci = toLocalIsoDate(today);
    const co = toLocalIsoDate(twoDaysOut);

    const chips = document.querySelectorAll('.prompt-chip');
    if (chips[0]) {
      chips[0].dataset.prompt = `List available Deluxe rooms from ${ci} to ${co} for 2 guests`;
    }
    if (chips[1]) {
      chips[1].dataset.prompt = `Book a Standard room for 2 guests from ${ci} to ${co}`;
      chips[1].textContent = `Book Standard (${ci.slice(5)} to ${co.slice(5)})`;
    }
  }

  initNotifications() {
    const btn = document.getElementById('notifications-btn');
    const panel = document.getElementById('notifications-panel');
    const markAllBtn = document.getElementById('notif-mark-all-btn');
    if (!btn || !panel) return;

    const closePanel = () => {
      panel.classList.remove('open');
      btn.setAttribute('aria-expanded', 'false');
    };

    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      const willOpen = !panel.classList.contains('open');
      panel.classList.toggle('open', willOpen);
      btn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    });

    markAllBtn?.addEventListener('click', () => {
      const items = this.buildNotifications(store.getState());
      store.markNotificationsRead(items.map((i) => i.id));
    });

    document.addEventListener('click', (e) => {
      if (!panel.contains(e.target) && e.target !== btn) {
        closePanel();
      }
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && panel.classList.contains('open')) {
        closePanel();
      }
    });
  }

  buildNotifications(state) {
    const todayIso = toLocalIsoDate(new Date());
    const rooms = state.rooms || [];
    const reservations = state.reservations || [];
    const role = state.currentRole || 'receptionist';
    const currentCustomerId = state.currentCustomerId || 1;
    const roomsById = new Map(rooms.map((r) => [r.room_id, r]));
    const items = [];

    // Guest role: strictly isolated to this guest's own bookings only
    if (role === 'guest') {
      const ownBookings = reservations.filter(
        (r) => Number(r.customer_id ?? r.CustomerId) === Number(currentCustomerId)
      );

      ownBookings
        .filter((r) => r.status === 'RESERVED' && r.check_in >= todayIso)
        .slice(0, 5)
        .forEach((r) => {
          const id = r.booking_id ?? r.id;
          const roomNo = r.room?.room_no || roomsById.get(r.room_id)?.room_no || r.room_id;
          const isToday = r.check_in === todayIso;
          items.push({
            id: `guest-stay-${id}-${r.check_in}`,
            title: isToday ? `Your Check-In Today: Room ${roomNo}` : `Upcoming Stay: Room ${roomNo}`,
            sub: `Booking #${id} · ${r.check_in} to ${r.check_out} (Check-in 14:00)`,
            badge: isToday ? 'TODAY' : 'UPCOMING',
            badgeClass: 'badge-reserved',
            action: () => this.navigateWithFilter('page-bookings', { reservationSearch: String(id), reservationStatus: '', reservationRoomType: '' }),
          });
        });

      ownBookings
        .filter((r) => r.status === 'CHECKED_IN')
        .forEach((r) => {
          const id = r.booking_id ?? r.id;
          const roomNo = r.room?.room_no || roomsById.get(r.room_id)?.room_no || r.room_id;
          items.push({
            id: `guest-inhouse-${id}`,
            title: `In-House Stay: Room ${roomNo}`,
            sub: `Booking #${id} · Check-out ${r.check_out} by 12:00`,
            badge: 'IN-HOUSE',
            badgeClass: 'badge-available',
            action: () => this.navigateWithFilter('page-bookings', { reservationSearch: String(id), reservationStatus: '', reservationRoomType: '' }),
          });
        });

      return items;
    }

    // Receptionist role: today's arrivals, departures, and dirty rooms awaiting housekeeping
    if (role === 'receptionist') {
      reservations
        .filter((r) => r.status === 'RESERVED' && r.check_in === todayIso)
        .forEach((r) => {
          const id = r.booking_id ?? r.id;
          const roomNo = r.room?.room_no || roomsById.get(r.room_id)?.room_no || r.room_id;
          const guest = r.customer?.full_name || `Guest #${r.customer_id}`;
          items.push({
            id: `rc-arr-${id}-${todayIso}`,
            title: `Arrival Today: ${guest}`,
            sub: `Room ${roomNo} · Booking #${id} (${r.check_in} to ${r.check_out})`,
            badge: 'ARRIVAL',
            badgeClass: 'badge-reserved',
            action: () => this.navigateWithFilter('page-bookings', { reservationSearch: String(id), reservationStatus: '', reservationRoomType: '' }),
          });
        });

      reservations
        .filter((r) => r.status === 'CHECKED_IN' && r.check_out === todayIso)
        .forEach((r) => {
          const id = r.booking_id ?? r.id;
          const roomNo = r.room?.room_no || roomsById.get(r.room_id)?.room_no || r.room_id;
          const guest = r.customer?.full_name || `Guest #${r.customer_id}`;
          items.push({
            id: `rc-dep-${id}-${todayIso}`,
            title: `Departure Today: ${guest}`,
            sub: `Room ${roomNo} · Booking #${id} (Check-out 12:00)`,
            badge: 'CHECK-OUT',
            badgeClass: 'badge-occupied',
            action: () => this.navigateWithFilter('page-bookings', { reservationSearch: String(id), reservationStatus: '', reservationRoomType: '' }),
          });
        });

      rooms
        .filter((r) => r.status === 'DIRTY')
        .slice(0, 5)
        .forEach((r) => {
          items.push({
            id: `rc-dirty-${r.room_id}`,
            title: `Room ${r.room_no} needs housekeeping`,
            sub: `${r.room_type} · Floor ${r.floor}`,
            badge: 'DIRTY',
            badgeClass: 'badge-dirty',
            action: () => this.navigateWithFilter('page-rooms', { roomStatus: 'DIRTY', roomType: '', roomSearch: r.room_no }),
          });
        });

      return items;
    }

    // Manager role: oversight summary, maintenance alerts, and today's arrivals
    rooms
      .filter((r) => r.status === 'MAINTENANCE')
      .forEach((r) => {
        items.push({
          id: `mg-maint-${r.room_id}`,
          title: `Maintenance Alert: Room ${r.room_no}`,
          sub: `${r.room_type} · Floor ${r.floor} out of service`,
          badge: 'MAINT',
          badgeClass: 'badge-maintenance',
          action: () => this.navigateWithFilter('page-rooms', { roomStatus: 'MAINTENANCE', roomType: '', roomSearch: r.room_no }),
        });
      });

    const todayArrivals = reservations.filter((r) => r.status === 'RESERVED' && r.check_in === todayIso);
    if (todayArrivals.length > 0) {
      items.push({
        id: `mg-arr-summary-${todayIso}-${todayArrivals.length}`,
        title: `${todayArrivals.length} Arrival${todayArrivals.length > 1 ? 's' : ''} Scheduled Today`,
        sub: `Click to review front-desk check-in queue for ${todayIso}`,
        badge: 'SHIFT',
        badgeClass: 'badge-reserved',
        action: () => this.navigateWithFilter('page-bookings', { reservationStatus: 'RESERVED', reservationRoomType: '', reservationSearch: '' }),
      });
    }

    const dirtyCount = rooms.filter((r) => r.status === 'DIRTY').length;
    if (dirtyCount > 0) {
      items.push({
        id: `mg-dirty-summary-${dirtyCount}`,
        title: `${dirtyCount} Room${dirtyCount > 1 ? 's' : ''} Awaiting Turnover`,
        sub: 'Review housekeeping progress in Room Inventory',
        badge: 'HK',
        badgeClass: 'badge-dirty',
        action: () => this.navigateWithFilter('page-rooms', { roomStatus: 'DIRTY', roomType: '', roomSearch: '' }),
      });
    }

    return items;
  }

  renderNotifications(state) {
    const badgeEl = document.getElementById('notif-badge');
    const listEl = document.getElementById('notif-list');
    const titleEl = document.querySelector('.notif-panel-title');
    const panel = document.getElementById('notifications-panel');
    const btn = document.getElementById('notifications-btn');
    if (!badgeEl || !listEl) return;

    const roleTitles = {
      guest: 'My Stay Notifications',
      receptionist: 'Front Desk Notifications',
      manager: 'Manager Alerts',
    };
    if (titleEl) {
      titleEl.textContent = roleTitles[state.currentRole] || 'Notifications';
    }

    const items = this.buildNotifications(state);
    const readIds = state.readNotificationIds || new Set();
    const unreadCount = items.filter((i) => !readIds.has(i.id)).length;

    if (unreadCount > 0) {
      badgeEl.textContent = unreadCount > 99 ? '99+' : String(unreadCount);
      badgeEl.hidden = false;
    } else {
      badgeEl.hidden = true;
    }

    if (items.length === 0) {
      listEl.innerHTML = `<div class="notif-empty">All caught up. No arrivals, departures, or room alerts for today.</div>`;
      return;
    }

    listEl.innerHTML = items
      .map((item) => {
        const isUnread = !readIds.has(item.id);
        return `
          <button type="button" class="notif-item ${isUnread ? 'unread' : ''}" data-notif-id="${item.id}">
            <div>
              <span class="notif-item-title">${item.title.replace(/</g, '&lt;')}</span>
              <span class="notif-item-sub">${item.sub.replace(/</g, '&lt;')}</span>
            </div>
            <span class="status-badge ${item.badgeClass}">${item.badge}</span>
          </button>
        `;
      })
      .join('');

    listEl.querySelectorAll('.notif-item').forEach((el, idx) => {
      el.addEventListener('click', () => {
        const item = items[idx];
        if (!item) return;
        store.markNotificationsRead([item.id]);
        panel?.classList.remove('open');
        btn?.setAttribute('aria-expanded', 'false');
        item.action();
      });
    });
  }

  initGlobalSearch() {
    const input = document.getElementById('global-search-input');
    const resultsEl = document.getElementById('global-search-results');
    if (!input || !resultsEl) return;

    const closeResults = () => {
      resultsEl.classList.remove('open');
      resultsEl.innerHTML = '';
    };

    const renderResults = (query) => {
      const q = query.trim().toLowerCase();
      if (!q) {
        closeResults();
        return;
      }

      const { rooms, reservations } = store.getState();
      const matchedRooms = (rooms || [])
        .filter(
          (r) =>
            r.room_no.toLowerCase().includes(q) ||
            r.room_type.toLowerCase().includes(q) ||
            r.status.toLowerCase().includes(q) ||
            `floor ${r.floor}`.includes(q)
        )
        .slice(0, 4);

      const matchedBookings = (reservations || [])
        .filter((b) => {
          const idStr = String(b.booking_id ?? b.BookingId ?? b.id ?? '');
          const guestName = (b.customer?.full_name || '').toLowerCase();
          const roomNo = (b.room?.room_no || '').toLowerCase();
          const status = (b.status || '').toLowerCase();
          return (
            idStr.includes(q) ||
            guestName.includes(q) ||
            roomNo.includes(q) ||
            status.includes(q)
          );
        })
        .slice(0, 4);

      if (matchedRooms.length === 0 && matchedBookings.length === 0) {
        resultsEl.innerHTML = `<div class="search-result-item"><span class="search-result-sub">No matching rooms or bookings for "${query.replace(/</g, '&lt;')}"</span></div>`;
        resultsEl.classList.add('open');
        return;
      }

      const itemsHtml = [
        ...matchedRooms.map(
          (r) => `
          <button type="button" class="search-result-item" data-kind="room" data-value="${r.room_no}">
            <span class="search-result-title">Room ${r.room_no} (${r.room_type})</span>
            <span class="search-result-sub">Floor ${r.floor} &bull; ${r.status}</span>
          </button>`
        ),
        ...matchedBookings.map((b) => {
          const id = b.booking_id ?? b.BookingId ?? b.id;
          const guest = b.customer?.full_name || `Customer #${b.customer_id ?? b.CustomerId ?? ''}`;
          return `
          <button type="button" class="search-result-item" data-kind="booking" data-value="${id}">
            <span class="search-result-title">Booking #${id} &bull; ${guest}</span>
            <span class="search-result-sub">${b.check_in || ''} to ${b.check_out || ''} &bull; ${b.status || ''}</span>
          </button>`;
        }),
      ].join('');

      resultsEl.innerHTML = itemsHtml;
      resultsEl.classList.add('open');

      resultsEl.querySelectorAll('.search-result-item[data-kind]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const { kind, value } = btn.dataset;
          if (kind === 'room') {
            this.navigateWithFilter('page-rooms', { roomSearch: value, roomStatus: '', roomType: '' });
          } else if (kind === 'booking') {
            this.navigateWithFilter('page-bookings', { reservationSearch: value, reservationStatus: '', reservationRoomType: '' });
          }
          input.value = '';
          closeResults();
        });
      });
    };

    input.addEventListener('input', (e) => renderResults(e.target.value));

    document.addEventListener('keydown', (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        const sidebar = document.getElementById('app-sidebar');
        const shell = document.getElementById('workspace-shell');
        if (sidebar?.classList.contains('collapsed')) {
          sidebar.classList.remove('collapsed');
          shell?.classList.remove('sidebar-collapsed');
        }
        input.focus();
        input.select();
      } else if (e.key === 'Escape' && resultsEl.classList.contains('open')) {
        closeResults();
      }
    });

    document.addEventListener('click', (e) => {
      if (!resultsEl.contains(e.target) && e.target !== input) {
        closeResults();
      }
    });
  }

  navigateWithFilter(pageId, filterPatch = {}) {
    if ('roomStatus' in filterPatch) {
      const el = document.getElementById('filter-room-status');
      if (el) el.value = filterPatch.roomStatus;
    }
    if ('roomType' in filterPatch) {
      const el = document.getElementById('filter-room-type');
      if (el) el.value = filterPatch.roomType;
    }
    if ('roomSearch' in filterPatch) {
      const el = document.getElementById('search-rooms-input');
      if (el) el.value = filterPatch.roomSearch;
    }
    if ('reservationStatus' in filterPatch) {
      const el = document.getElementById('filter-res-status');
      if (el) el.value = filterPatch.reservationStatus;
    }
    if ('reservationRoomType' in filterPatch) {
      const el = document.getElementById('filter-res-room-type');
      if (el) el.value = filterPatch.reservationRoomType;
    }
    if ('reservationSearch' in filterPatch) {
      const el = document.getElementById('search-bookings-input');
      if (el) el.value = filterPatch.reservationSearch;
    }
    store.setFilters(filterPatch);
    this.switchPage(pageId);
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
    const twoDaysOut = new Date(today);
    twoDaysOut.setDate(today.getDate() + 2);

    if (checkInInput) checkInInput.value = toLocalIsoDate(today);
    if (checkOutInput) checkOutInput.value = toLocalIsoDate(twoDaysOut);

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
          // Group available rooms by room_type so users book by category rather than room number
          const groupedByType = new Map();
          quotes.forEach((q) => {
            const key = q.room_type || 'STANDARD';
            if (!groupedByType.has(key)) {
              groupedByType.set(key, { sample: q, count: 0 });
            }
            groupedByType.get(key).count += 1;
          });

          resultsContainer.innerHTML = [...groupedByType.entries()]
            .map(([typeKey, { sample: q, count }]) => {
              const displayType = typeKey
                .toLowerCase()
                .replace(/_/g, ' ')
                .replace(/\b\w/g, (c) => c.toUpperCase());
              return `
              <article class="quote-card">
                <div>
                  <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                    <span class="status-badge badge-available">${count} Available</span>
                    <span style="font-size: 0.85rem; font-weight: 700; color: var(--text-primary);">${displayType}</span>
                  </div>
                  <div style="font-size: 0.8rem; color: var(--text-muted); margin-bottom: 10px;">
                    ${q.stay_duration_nights} Nights &bull; Up to ${q.max_occupancy} Guests &bull; Room assigned at check-in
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
                    data-room-type="${displayType}"
                    data-in="${ci}"
                    data-out="${co}"
                    data-guests="${guests}"
                  >
                    Book ${displayType} via Assistant
                  </button>
                </div>
              </article>
            `;
            })
            .join('');

          resultsContainer.querySelectorAll('.book-quote-btn').forEach((btn) => {
            btn.addEventListener('click', (e) => {
              const { roomType: rType, in: rIn, out: rOut, guests: rGuests } = e.currentTarget.dataset;
              this.openChatAndSend(
                `Book a ${rType} room for ${rGuests} guests from ${rIn} to ${rOut}.`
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
        store.switchRole(newRole);
        this.updateShiftHeader();
        await this.refreshData();
        this.showToast(`Switched active role to ${newRole.toUpperCase()} (isolated chat session).`, 'success');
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

      const resList = reservations || [];
      const prevKnown = store.getState().knownBookingIds;
      const currentIds = new Set(resList.map((r) => r.booking_id ?? r.id));

      if (prevKnown !== null) {
        const newBookings = resList.filter((r) => !prevKnown.has(r.booking_id ?? r.id));
        if (newBookings.length > 0 && store.getState().currentRole !== 'guest') {
          const latest = newBookings[0];
          const bId = latest.booking_id ?? latest.id;
          this.showToast(
            `New reservation detected: Booking #${bId} (${latest.check_in} to ${latest.check_out}).`,
            'info'
          );
        }
      }

      store.setState({
        rooms: rooms || [],
        reservations: resList,
        dailyReport: report,
        knownBookingIds: currentIds,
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
