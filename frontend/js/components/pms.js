// Renders tinted KPI cards, Travl booking schedule calendar, donut & bar stats, rooms grid, and bookings table.

import { api } from '../api.js?v=20261215d';
import { store } from '../state.js?v=20261215d';

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

const WEEKDAY_SHORT = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

function escapeHtml(value) {
  if (value === null || value === undefined) return '';
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function toIsoDate(year, month, day) {
  const m = String(month + 1).padStart(2, '0');
  const d = String(day).padStart(2, '0');
  return `${year}-${m}-${d}`;
}

function calcNights(checkIn, checkOut) {
  if (!checkIn || !checkOut) return 0;
  const d1 = new Date(`${checkIn}T00:00:00`);
  const d2 = new Date(`${checkOut}T00:00:00`);
  const diff = Math.round((d2 - d1) / 86400000);
  return diff > 0 ? diff : 0;
}

function normalizeBooking(b, roomsById) {
  const rawBookingId = b.booking_id ?? b.BookingId ?? b.id;
  const rawCustomerId = b.customer_id ?? b.CustomerId;
  const rawRoomId = b.room_id ?? b.RoomId;
  const roomObj = b.room || (roomsById ? roomsById.get(rawRoomId) : null) || null;
  const custObj = b.customer || null;
  const checkIn = b.check_in ?? b.CheckIn ?? '';
  const checkOut = b.check_out ?? b.CheckOut ?? '';
  const nights = calcNights(checkIn, checkOut);
  const basePrice = roomObj && roomObj.base_price != null ? parseFloat(roomObj.base_price) : null;
  const estimatedTotal = basePrice !== null && nights > 0 ? basePrice * nights * 1.1 : null;

  return {
    bookingId: rawBookingId,
    displayId: rawBookingId !== null && rawBookingId !== undefined ? `#${rawBookingId}` : 'N/A',
    customerId: rawCustomerId,
    customerName: custObj?.full_name || null,
    customerPhone: custObj?.phone || null,
    customerEmail: custObj?.email || null,
    roomId: rawRoomId,
    roomNo: roomObj?.room_no || String(rawRoomId ?? ''),
    roomType: roomObj?.room_type || '',
    checkIn,
    checkOut,
    nights,
    estimatedTotal,
    status: b.status ?? b.Status ?? '',
  };
}

export class PmsRenderer {
  constructor(appController) {
    this.app = appController;
  }

  renderKpis(state) {
    const container = document.getElementById('kpi-metrics-container');
    if (!container) return;

    const { rooms, reservations, isLoading } = state;
    if (isLoading && rooms.length === 0 && reservations.length === 0) {
      container.innerHTML = `
        <div class="kpi-card tint-cyan"><div class="kpi-body"><span class="kpi-label">Loading hotel metrics...</span></div></div>
      `;
      return;
    }

    const roomsById = new Map(rooms.map((r) => [r.room_id, r]));
    const totalRooms = rooms.length || 23;
    const availableRooms = rooms.filter((r) => r.status === 'AVAILABLE').length;
    const activeReservations = reservations.filter((r) => r.status !== 'CANCELLED');
    const reservedCount = reservations.filter((r) => r.status === 'RESERVED').length;
    const checkedInCount = reservations.filter((r) => r.status === 'CHECKED_IN').length;
    const checkedOutCount = reservations.filter((r) => r.status === 'CHECKED_OUT').length;
    const uniqueCustomers = new Set(activeReservations.map((r) => r.customer_id)).size;
    const confirmedRevenue = activeReservations.reduce((sum, r) => {
      const nb = normalizeBooking(r, roomsById);
      return sum + (nb.estimatedTotal || 0);
    }, 0);

    container.innerHTML = `
      <div class="kpi-card tint-cyan">
        <div class="kpi-card-top">
          <div class="kpi-icon-tile" aria-hidden="true">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="9" />
              <polyline points="12 7 12 12 15 15" />
            </svg>
          </div>
        </div>
        <div class="kpi-body">
          <span class="kpi-label">Scheduled Check-In</span>
          <span class="kpi-value">${reservedCount}</span>
        </div>
        <span class="kpi-meta">Available Rooms: ${availableRooms} / ${totalRooms}</span>
      </div>

      <div class="kpi-card tint-green">
        <div class="kpi-card-top">
          <div class="kpi-icon-tile" aria-hidden="true">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
              <polyline points="16 17 21 12 16 7" />
              <line x1="21" y1="12" x2="9" y2="12" />
            </svg>
          </div>
        </div>
        <div class="kpi-body">
          <span class="kpi-label">In-House &amp; Checked-Out</span>
          <span class="kpi-value">${checkedInCount + checkedOutCount}</span>
        </div>
        <span class="kpi-meta">In-House: ${checkedInCount} &bull; Completed: ${checkedOutCount}</span>
      </div>

      <div class="kpi-card tint-pink">
        <div class="kpi-card-top">
          <div class="kpi-icon-tile" aria-hidden="true">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
              <circle cx="9" cy="7" r="4" />
              <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
              <path d="M16 3.13a4 4 0 0 1 0 7.75" />
            </svg>
          </div>
        </div>
        <div class="kpi-body">
          <span class="kpi-label">Unique Booked Customers</span>
          <span class="kpi-value">${uniqueCustomers}</span>
        </div>
        <span class="kpi-meta">Active Reservations: ${activeReservations.length}</span>
      </div>

      <div class="kpi-card tint-amber">
        <div class="kpi-card-top">
          <div class="kpi-icon-tile" aria-hidden="true">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="12" y1="1" x2="12" y2="23" />
              <path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6" />
            </svg>
          </div>
        </div>
        <div class="kpi-body">
          <span class="kpi-label">Total Booked Amount</span>
          <span class="kpi-value">$${confirmedRevenue.toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}</span>
        </div>
        <span class="kpi-meta">Currency: HKD (${reservations.length} records)</span>
      </div>
    `;
  }

  renderDashboardCalendarAndOverview(state) {
    this.renderCalendarPanel(state);
    this.renderOverviewRightColumn(state);
  }

  renderCalendarPanel(state) {
    const monthLabel = document.getElementById('calendar-month-label');
    const gridEl = document.getElementById('calendar-days-grid');
    const scheduleEl = document.getElementById('calendar-schedule-list');
    const scheduleHeading = document.getElementById('schedule-list-heading');
    if (!gridEl || !scheduleEl) return;

    const { calendarYear, calendarMonth, selectedDate, reservations, isLoading, loadError } = state;
    if (monthLabel) {
      monthLabel.textContent = `${MONTH_NAMES[calendarMonth]} ${calendarYear}`;
    }

    const firstDayOfMonth = new Date(calendarYear, calendarMonth, 1).getDay();
    const daysInMonth = new Date(calendarYear, calendarMonth + 1, 0).getDate();
    const prevMonthDays = new Date(calendarYear, calendarMonth, 0).getDate();

    const todayNow = new Date();
    const todayIso = toIsoDate(todayNow.getFullYear(), todayNow.getMonth(), todayNow.getDate());

    const activeBookings = reservations.filter((b) => b.status !== 'CANCELLED');
    const countBookingsOnDate = (isoDate) =>
      activeBookings.filter((b) => isoDate >= b.check_in && isoDate < b.check_out).length;

    const cells = [];

    for (let i = firstDayOfMonth - 1; i >= 0; i--) {
      const dayNum = prevMonthDays - i;
      cells.push(`
        <button type="button" class="calendar-day outside-month" disabled aria-label="Previous month day ${dayNum}">
          <span>${dayNum}</span>
        </button>
      `);
    }

    for (let day = 1; day <= daysInMonth; day++) {
      const iso = toIsoDate(calendarYear, calendarMonth, day);
      const count = countBookingsOnDate(iso);
      const isToday = iso === todayIso;
      const isSelected = iso === selectedDate;
      const classes = [
        'calendar-day',
        isToday ? 'is-today' : '',
        isSelected ? 'is-selected' : '',
      ]
        .filter(Boolean)
        .join(' ');

      cells.push(`
        <button
          type="button"
          class="${classes}"
          data-iso="${iso}"
          aria-pressed="${isSelected ? 'true' : 'false'}"
          aria-label="${iso}, ${count} scheduled stays"
        >
          <span>${day}</span>
          ${count > 0 ? `<span class="calendar-day-marker">${count}</span>` : ''}
        </button>
      `);
    }

    const remaining = (7 - (cells.length % 7)) % 7;
    for (let nextDay = 1; nextDay <= remaining; nextDay++) {
      cells.push(`
        <button type="button" class="calendar-day outside-month" disabled aria-label="Next month day ${nextDay}">
          <span>${nextDay}</span>
        </button>
      `);
    }

    gridEl.innerHTML = cells.join('');

    gridEl.querySelectorAll('.calendar-day:not(:disabled)').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        const iso = e.currentTarget.dataset.iso;
        const nextSelected = state.selectedDate === iso ? null : iso;
        store.setState({ selectedDate: nextSelected });
      });
    });

    if (scheduleHeading) {
      scheduleHeading.textContent = selectedDate
        ? `Scheduled Stays for ${selectedDate}`
        : 'Upcoming & In-House Booking Schedule';
    }

    if (isLoading && reservations.length === 0) {
      scheduleEl.innerHTML = `
        <div class="state-box">
          <h4>Loading booking schedule...</h4>
          <p>Fetching live reservations from the MySQL database.</p>
        </div>
      `;
      return;
    }

    if (loadError) {
      scheduleEl.innerHTML = `
        <div class="state-box">
          <h4>Unable to load booking schedule</h4>
          <p>${escapeHtml(loadError)}</p>
          <button type="button" class="btn btn-primary btn-compact" id="retry-schedule-btn">Retry Sync</button>
        </div>
      `;
      document.getElementById('retry-schedule-btn')?.addEventListener('click', () => {
        this.app.refreshData();
      });
      return;
    }

    let scheduledItems = activeBookings;
    if (selectedDate) {
      scheduledItems = activeBookings.filter(
        (b) => selectedDate >= b.check_in && selectedDate <= b.check_out
      );
    } else {
      scheduledItems = activeBookings
        .filter((b) => b.status === 'RESERVED' || b.status === 'CHECKED_IN')
        .slice(0, 5);
    }

    if (scheduledItems.length === 0) {
      scheduleEl.innerHTML = `
        <div class="state-box">
          <h4>${selectedDate ? `No stays scheduled on ${selectedDate}` : 'No active upcoming bookings'}</h4>
          <p>${
            selectedDate
              ? 'Select a date with a booking badge on the calendar, or clear the date filter to view all upcoming reservations.'
              : 'Use the Assistant or Rate Calculator to create a new reservation.'
          }</p>
          <div style="display: flex; justify-content: center; gap: 10px; flex-wrap: wrap;">
            ${
              selectedDate
                ? `<button type="button" class="btn btn-compact" id="clear-date-filter-btn">Show All Upcoming</button>`
                : ''
            }
            <button type="button" class="btn btn-primary btn-compact" id="schedule-ask-assistant-btn">Book via Assistant</button>
          </div>
        </div>
      `;
      document.getElementById('clear-date-filter-btn')?.addEventListener('click', () => {
        store.setState({ selectedDate: null });
      });
      document.getElementById('schedule-ask-assistant-btn')?.addEventListener('click', () => {
        const targetDate = selectedDate || todayIso;
        this.app.openChatAndSend(`Check available rooms for 2 guests checking in on ${targetDate}.`);
      });
      return;
    }

    const roomsById = new Map((state.rooms || []).map((r) => [r.room_id, r]));
    scheduleEl.innerHTML = scheduledItems
      .map((b, idx) => {
        const nb = normalizeBooking(b, roomsById);
        const badgeClass = `badge-${nb.status.toLowerCase()}`;
        const canCheckIn = nb.status === 'RESERVED';
        const canCheckOut = nb.status === 'CHECKED_IN';
        const catSlug = (nb.roomType || 'standard').toLowerCase();
        const pillColors = ['', 'pill-crimson', 'pill-amber'];
        const pillClass = pillColors[idx % pillColors.length];
        const guestDisplay = nb.customerName
          ? `${nb.customerName} (Customer #${nb.customerId})`
          : `Customer #${nb.customerId}`;

        return `
          <div class="schedule-item">
            <div class="schedule-item-main">
              <div class="room-thumb-box cat-${escapeHtml(catSlug)}" aria-hidden="true">
                <span class="room-thumb-num">#${escapeHtml(nb.roomNo)}</span>
                <span class="room-thumb-tag">${escapeHtml((nb.roomType || 'ROOM').slice(0, 6))}</span>
              </div>
              <div class="schedule-item-info">
                <h4>${escapeHtml((nb.roomType || 'Room').replace('_', ' '))} ${escapeHtml(nb.roomNo)} (Booking ${escapeHtml(nb.displayId)})</h4>
                <p>${escapeHtml(guestDisplay)} &bull; ${escapeHtml(nb.checkIn)} to ${escapeHtml(nb.checkOut)}</p>
              </div>
            </div>
            <div class="action-btn-group">
              <span class="nights-pill ${pillClass}" title="${nb.nights} Nights">${nb.nights}N</span>
              <span class="status-badge ${badgeClass}">${escapeHtml(nb.status)}</span>
              ${
                canCheckIn
                  ? `<button type="button" class="btn btn-success btn-compact sched-checkin-btn" data-id="${nb.bookingId}" data-ref="${escapeHtml(nb.displayId)}" data-room="${escapeHtml(nb.roomNo)}">Check-In</button>`
                  : ''
              }
              ${
                canCheckOut
                  ? `<button type="button" class="btn btn-compact sched-checkout-btn" data-id="${nb.bookingId}" data-ref="${escapeHtml(nb.displayId)}" data-room="${escapeHtml(nb.roomNo)}">Check-Out</button>`
                  : ''
              }
            </div>
          </div>
        `;
      })
      .join('');

    scheduleEl.querySelectorAll('.sched-checkin-btn').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        const { id, ref, room } = e.currentTarget.dataset;
        this.requestCheckInConfirmation(Number(id), ref, room);
      });
    });

    scheduleEl.querySelectorAll('.sched-checkout-btn').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        const { id, ref, room } = e.currentTarget.dataset;
        this.requestCheckOutConfirmation(Number(id), ref, room);
      });
    });
  }

  renderOverviewRightColumn(state) {
    const container = document.getElementById('dashboard-right-overview');
    if (!container) return;

    const { rooms, reservations } = state;
    const totalRooms = rooms.length || 23;
    const availableRooms = rooms.filter((r) => r.status === 'AVAILABLE').length;
    const occupiedRooms = rooms.filter((r) => r.status === 'OCCUPIED').length;
    const housekeepingRooms = rooms.filter((r) => r.status === 'DIRTY' || r.status === 'CLEANING').length;
    const unavailableRooms = totalRooms - availableRooms;

    const availPercent = Math.round((availableRooms / totalRooms) * 100);
    const unavailPercent = Math.round((unavailableRooms / totalRooms) * 100);

    const totalRes = Math.max(reservations.length, 1);
    const resReserved = reservations.filter((r) => r.status === 'RESERVED').length;
    const resCheckedIn = reservations.filter((r) => r.status === 'CHECKED_IN').length;
    const resCheckedOut = reservations.filter((r) => r.status === 'CHECKED_OUT').length;
    const resCancelled = reservations.filter((r) => r.status === 'CANCELLED').length;

    const roomsById = new Map(rooms.map((r) => [r.room_id, r]));
    const activeSales = reservations
      .filter((r) => r.status !== 'CANCELLED')
      .reduce((acc, r) => acc + (normalizeBooking(r, roomsById).estimatedTotal || 0), 0);

    // Compute SVG Donut segments (circumference = 2 * pi * 42 = 263.89)
    const C = 263.89;
    const segs = [
      { count: resReserved, color: 'var(--chart-reserved)' },
      { count: resCheckedIn, color: 'var(--chart-checkin)' },
      { count: resCheckedOut, color: 'var(--chart-completed)' },
      { count: resCancelled, color: 'var(--chart-checkout)' },
    ];
    let offset = 0;
    const circlesHtml = segs
      .map((s) => {
        const len = (s.count / totalRes) * C;
        const dashArray = `${len.toFixed(2)} ${(C - len).toFixed(2)}`;
        const dashOffset = (-offset).toFixed(2);
        offset += len;
        if (s.count === 0) return '';
        return `<circle cx="56" cy="56" r="42" fill="transparent" stroke="${s.color}" stroke-width="14" stroke-dasharray="${dashArray}" stroke-dashoffset="${dashOffset}" transform="rotate(-90 56 56)" />`;
      })
      .join('');

    // Compute Check-In vs Check-Out activity by weekday (Sun=0 .. Sat=6) from real bookings
    const checkInByDay = [0, 0, 0, 0, 0, 0, 0];
    const checkOutByDay = [0, 0, 0, 0, 0, 0, 0];
    reservations.forEach((r) => {
      if (r.status === 'CANCELLED') return;
      if (r.check_in) {
        const dIn = new Date(`${r.check_in}T00:00:00`);
        if (!Number.isNaN(dIn.getTime())) checkInByDay[dIn.getDay()] += 1;
      }
      if (r.check_out) {
        const dOut = new Date(`${r.check_out}T00:00:00`);
        if (!Number.isNaN(dOut.getTime())) checkOutByDay[dOut.getDay()] += 1;
      }
    });
    const maxDayVal = Math.max(...checkInByDay, ...checkOutByDay, 1);

    const barsHtml = WEEKDAY_SHORT.map((dayLabel, idx) => {
      const ciCount = checkInByDay[idx];
      const coCount = checkOutByDay[idx];
      const ciHeight = Math.max(Math.round((ciCount / maxDayVal) * 92), 6);
      const coHeight = Math.max(Math.round((coCount / maxDayVal) * 92), 6);
      return `
        <div class="bar-day-col" title="${dayLabel}: ${ciCount} Check-Ins, ${coCount} Check-Outs">
          <div class="bar-pair">
            <div class="bar-stick checkin" style="height: ${ciHeight}px;"></div>
            <div class="bar-stick checkout" style="height: ${coHeight}px;"></div>
          </div>
          <span class="bar-day-label">${dayLabel}</span>
        </div>
      `;
    }).join('');

    container.innerHTML = `
      <div class="panel-card">
        <div class="panel-header">
          <div>
            <h3 class="panel-title">Reservation Stats &amp; Schedule Breakdown</h3>
            <p class="panel-subtitle">Status distribution and weekly arrival/departure volume</p>
          </div>
        </div>

        <div class="stats-charts-split">
          <div class="donut-box">
            <div class="donut-ring-wrap">
              <svg width="112" height="112" viewBox="0 0 112 112" role="img" aria-label="Reservations breakdown donut chart">
                <circle cx="56" cy="56" r="42" fill="transparent" stroke="var(--bg-elevated)" stroke-width="14" />
                ${circlesHtml}
                <text x="56" y="53" text-anchor="middle" fill="var(--text-primary)" font-family="var(--font-display)" font-size="18" font-weight="700">${reservations.length}</text>
                <text x="56" y="68" text-anchor="middle" fill="var(--text-muted)" font-size="9" font-weight="600">Bookings</text>
              </svg>
              <div class="donut-legend">
                <div class="legend-item">
                  <span class="legend-swatch" style="background-color: var(--chart-reserved);"></span>
                  <span>Reserved (${resReserved})</span>
                </div>
                <div class="legend-item">
                  <span class="legend-swatch" style="background-color: var(--chart-checkin);"></span>
                  <span>Checked In (${resCheckedIn})</span>
                </div>
                <div class="legend-item">
                  <span class="legend-swatch" style="background-color: var(--chart-completed);"></span>
                  <span>Checked Out (${resCheckedOut})</span>
                </div>
                <div class="legend-item">
                  <span class="legend-swatch" style="background-color: var(--chart-checkout);"></span>
                  <span>Cancelled (${resCancelled})</span>
                </div>
              </div>
            </div>
            <div class="donut-total-sales">
              <strong>$${activeSales.toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 0 })} HKD</strong>
              <span>Active Booked Sales Value</span>
            </div>
          </div>

          <div class="bar-chart-box">
            <div class="bar-chart-legend">
              <div class="legend-item">
                <span class="legend-swatch" style="background-color: var(--chart-checkin);"></span>
                <span>Check In: <strong>${resReserved + resCheckedIn}</strong></span>
              </div>
              <div class="legend-item">
                <span class="legend-swatch" style="background-color: var(--chart-checkout);"></span>
                <span>Check Out: <strong>${resCheckedOut}</strong></span>
              </div>
            </div>
            <div class="bar-columns-grid" role="img" aria-label="Check-in and check-out counts by day of week">
              ${barsHtml}
            </div>
          </div>
        </div>
      </div>

      <div class="emerald-banners-grid">
        <div class="emerald-banner">
          <div class="emerald-banner-top">
            <span class="emerald-banner-label">Available Room Today</span>
            <span class="emerald-banner-val">${availableRooms}</span>
          </div>
          <div class="progress-track" role="progressbar" aria-valuenow="${availPercent}" aria-valuemin="0" aria-valuemax="100" aria-label="Available rooms percentage">
            <div class="progress-fill" style="width: ${availPercent}%;"></div>
          </div>
        </div>

        <div class="emerald-banner">
          <div class="emerald-banner-top">
            <span class="emerald-banner-label">Occupied &amp; Offline Today</span>
            <span class="emerald-banner-val">${unavailableRooms}</span>
          </div>
          <div class="progress-track" role="progressbar" aria-valuenow="${unavailPercent}" aria-valuemin="0" aria-valuemax="100" aria-label="Unavailable rooms percentage">
            <div class="progress-fill" style="width: ${unavailPercent}%;"></div>
          </div>
        </div>
      </div>

      <div class="panel-card">
        <div class="summary-mini-grid">
          <div class="summary-mini-cell">
            <strong>${totalRooms}</strong>
            <span>Total Rooms</span>
          </div>
          <div class="summary-mini-cell">
            <strong>${availableRooms}</strong>
            <span>Ready Clean</span>
          </div>
          <div class="summary-mini-cell">
            <strong>${housekeepingRooms}</strong>
            <span>Housekeeping</span>
          </div>
          <div class="summary-mini-cell">
            <strong>${occupiedRooms}</strong>
            <span>Occupied Now</span>
          </div>
        </div>

        <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-top: 18px; padding-top: 16px; border-top: 1px solid var(--border-subtle);">
          <div>
            <strong style="font-size: 0.9rem; color: var(--text-primary); display: block;">Manage Rooms &amp; Ledger</strong>
            <span style="font-size: 0.78rem; color: var(--text-muted);">Inspect full reservation records or ask the Assistant to book</span>
          </div>
          <div class="action-btn-group">
            <button type="button" class="btn btn-compact" id="jump-to-bookings-btn">Open Bookings</button>
            <button type="button" class="btn btn-primary btn-compact" id="jump-to-rooms-btn">Open Room List</button>
          </div>
        </div>
      </div>
    `;

    document.getElementById('jump-to-bookings-btn')?.addEventListener('click', () => {
      this.app.switchPage('page-bookings');
    });
    document.getElementById('jump-to-rooms-btn')?.addEventListener('click', () => {
      this.app.switchPage('page-rooms');
    });
  }

  renderRoomsGrid(state) {
    const container = document.getElementById('rooms-grid-container');
    if (!container) return;

    const { rooms, filters, isLoading, loadError } = state;
    const navBadge = document.getElementById('nav-rooms-count');
    if (navBadge) navBadge.textContent = rooms.length;

    if (isLoading && rooms.length === 0) {
      container.innerHTML = `
        <div class="state-box" style="grid-column: 1 / -1;">
          <h4>Loading room inventory...</h4>
          <p>Retrieving physical status and rates for all hotel rooms.</p>
        </div>
      `;
      return;
    }

    if (loadError && rooms.length === 0) {
      container.innerHTML = `
        <div class="state-box" style="grid-column: 1 / -1;">
          <h4>Failed to load rooms</h4>
          <p>${escapeHtml(loadError)}</p>
          <button type="button" class="btn btn-primary btn-compact" id="retry-rooms-btn">Retry</button>
        </div>
      `;
      document.getElementById('retry-rooms-btn')?.addEventListener('click', () => {
        this.app.refreshData();
      });
      return;
    }

    let filtered = [...rooms];
    if (filters.roomStatus) {
      filtered = filtered.filter((r) => r.status === filters.roomStatus);
    }
    if (filters.roomType) {
      filtered = filtered.filter((r) => r.room_type === filters.roomType);
    }
    if (filters.roomSearch) {
      const q = filters.roomSearch.toLowerCase().trim();
      filtered = filtered.filter(
        (r) =>
          r.room_no.toLowerCase().includes(q) ||
          r.room_type.toLowerCase().includes(q) ||
          `floor ${r.floor}`.includes(q)
      );
    }

    if (filtered.length === 0) {
      container.innerHTML = `
        <div class="state-box" style="grid-column: 1 / -1;">
          <h4>No rooms match the active filters</h4>
          <p>Clear your status or category filters to view all ${rooms.length} rooms.</p>
          <button type="button" class="btn btn-compact" id="reset-room-filters-btn">Reset Room Filters</button>
        </div>
      `;
      document.getElementById('reset-room-filters-btn')?.addEventListener('click', () => {
        this.app.resetRoomFilters();
      });
      return;
    }

    container.innerHTML = filtered
      .map((room) => {
        const badgeClass = `badge-${room.status.toLowerCase()}`;
        const canClean = room.status === 'DIRTY';
        const canMarkReady = room.status === 'CLEANING';

        return `
          <article class="room-card" data-room-id="${room.room_id}">
            <div class="room-card-top">
              <div>
                <h3 class="room-card-title">Room ${escapeHtml(room.room_no)}</h3>
                <span class="room-card-category">${escapeHtml(room.room_type.replace('_', ' '))}</span>
              </div>
              <span class="status-badge ${badgeClass}">${escapeHtml(room.status)}</span>
            </div>

            <div class="room-specs">
              <div>
                <span class="room-spec-label">Floor</span>
                <span class="room-spec-val">Floor ${escapeHtml(room.floor)}</span>
              </div>
              <div>
                <span class="room-spec-label">Max Guests</span>
                <span class="room-spec-val">${escapeHtml(room.max_occupancy)} Guests</span>
              </div>
            </div>

            <div class="room-card-bottom">
              <div>
                <span class="room-rate-val">$${parseFloat(room.base_price).toFixed(0)}</span>
                <span class="room-rate-unit">HKD / night</span>
              </div>
              <div class="action-btn-group">
                ${
                  canClean
                    ? `<button type="button" class="btn btn-compact clean-room-btn" data-id="${room.room_id}" data-no="${escapeHtml(room.room_no)}">Start Cleaning</button>`
                    : ''
                }
                ${
                  canMarkReady
                    ? `<button type="button" class="btn btn-success btn-compact ready-room-btn" data-id="${room.room_id}" data-no="${escapeHtml(room.room_no)}">Mark Available</button>`
                    : ''
                }
                <button type="button" class="btn btn-compact ask-room-btn" data-no="${escapeHtml(room.room_no)}">Ask Assistant</button>
              </div>
            </div>
          </article>
        `;
      })
      .join('');

    container.querySelectorAll('.clean-room-btn').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        const { id, no } = e.currentTarget.dataset;
        this.requestRoomStatusConfirmation(Number(id), no, 'CLEANING');
      });
    });

    container.querySelectorAll('.ready-room-btn').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        const { id, no } = e.currentTarget.dataset;
        this.requestRoomStatusConfirmation(Number(id), no, 'AVAILABLE');
      });
    });

    container.querySelectorAll('.ask-room-btn').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        const roomNo = e.currentTarget.dataset.no;
        this.app.openChatAndSend(`Check details and availability for Room ${roomNo}.`);
      });
    });
  }

  renderReservationsTable(state) {
    const tbody = document.getElementById('reservations-tbody');
    if (!tbody) return;

    const { reservations, filters, isLoading, loadError } = state;
    const navBadge = document.getElementById('nav-bookings-count');
    if (navBadge) navBadge.textContent = reservations.length;

    if (isLoading && reservations.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="8">
            <div class="state-box">
              <h4>Loading reservations...</h4>
              <p>Fetching current bookings from the database.</p>
            </div>
          </td>
        </tr>
      `;
      return;
    }

    if (loadError && reservations.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="8">
            <div class="state-box">
              <h4>Error loading reservations</h4>
              <p>${escapeHtml(loadError)}</p>
            </div>
          </td>
        </tr>
      `;
      return;
    }

    const roomsById = new Map((state.rooms || []).map((r) => [r.room_id, r]));
    let filtered = reservations.map((b) => normalizeBooking(b, roomsById));

    if (filters.reservationStatus) {
      filtered = filtered.filter((nb) => nb.status === filters.reservationStatus);
    }
    if (filters.reservationRoomType) {
      filtered = filtered.filter((nb) => nb.roomType === filters.reservationRoomType);
    }
    if (filters.reservationSearch) {
      const q = filters.reservationSearch.toLowerCase().trim();
      filtered = filtered.filter((nb) => {
        const haystack = [
          `booking #${nb.bookingId}`,
          `#${nb.bookingId}`,
          String(nb.bookingId),
          `customer #${nb.customerId}`,
          `guest #${nb.customerId}`,
          `id ${nb.customerId}`,
          String(nb.customerId),
          nb.customerName || '',
          nb.customerPhone || '',
          nb.customerEmail || '',
          `room ${nb.roomNo}`,
          nb.roomNo,
          nb.roomType,
          nb.checkIn || '',
          nb.checkOut || '',
          nb.status || '',
        ]
          .join(' ')
          .toLowerCase();
        return haystack.includes(q);
      });
    }

    if (filtered.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="8">
            <div class="state-box">
              <h4>No matching reservations</h4>
              <p>Clear the booking filters or ask the Assistant to create a new reservation.</p>
              <button type="button" class="btn btn-compact" id="reset-booking-filters-btn">Reset Booking Filters</button>
            </div>
          </td>
        </tr>
      `;
      document.getElementById('reset-booking-filters-btn')?.addEventListener('click', () => {
        this.app.resetBookingFilters();
      });
      return;
    }

    tbody.innerHTML = filtered
      .map((nb) => {
        const badgeClass = `badge-${nb.status.toLowerCase()}`;
        const canCheckIn = nb.status === 'RESERVED';
        const canCheckOut = nb.status === 'CHECKED_IN';
        const canCancel = nb.status === 'RESERVED';

        return `
          <tr data-booking-id="${nb.bookingId}">
            <td>
              <span class="ref-code">${escapeHtml(nb.displayId)}</span>
            </td>
            <td>
              <span class="ref-code">#${escapeHtml(nb.customerId)}</span>
            </td>
            <td>
              <strong>${escapeHtml(nb.customerName || 'Unknown Guest')}</strong>
            </td>
            <td>
              <strong>Room ${escapeHtml(nb.roomNo)}</strong>
              <div style="font-size: 0.76rem; color: var(--text-secondary);">${escapeHtml(nb.roomType)}</div>
            </td>
            <td>
              <span style="font-family: var(--font-mono); font-size: 0.82rem; white-space: nowrap;">${escapeHtml(nb.checkIn)}</span>
            </td>
            <td>
              <div style="font-family: var(--font-mono); font-size: 0.82rem; white-space: nowrap;">${escapeHtml(nb.checkOut)}</div>
              <div style="font-size: 0.74rem; color: var(--text-muted);">${nb.nights} ${nb.nights === 1 ? 'Night' : 'Nights'}</div>
            </td>
            <td><span class="status-badge ${badgeClass}">${escapeHtml(nb.status)}</span></td>
            <td>
              <div class="action-btn-group">
                ${
                  canCheckIn
                    ? `<button type="button" class="btn btn-success btn-compact tbl-checkin-btn" data-id="${nb.bookingId}" data-ref="${escapeHtml(nb.displayId)}" data-room="${escapeHtml(nb.roomNo)}">Check-In</button>`
                    : ''
                }
                ${
                  canCheckOut
                    ? `<button type="button" class="btn btn-compact tbl-checkout-btn" data-id="${nb.bookingId}" data-ref="${escapeHtml(nb.displayId)}" data-room="${escapeHtml(nb.roomNo)}">Check-Out</button>`
                    : ''
                }
                ${
                  canCancel
                    ? `<button type="button" class="btn btn-danger btn-compact tbl-cancel-btn" data-id="${nb.bookingId}" data-ref="${escapeHtml(nb.displayId)}">Cancel</button>`
                    : ''
                }
              </div>
            </td>
          </tr>
        `;
      })
      .join('');

    tbody.querySelectorAll('.tbl-checkin-btn').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        const { id, ref, room } = e.currentTarget.dataset;
        this.requestCheckInConfirmation(Number(id), ref, room);
      });
    });

    tbody.querySelectorAll('.tbl-checkout-btn').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        const { id, ref, room } = e.currentTarget.dataset;
        this.requestCheckOutConfirmation(Number(id), ref, room);
      });
    });

    tbody.querySelectorAll('.tbl-cancel-btn').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        const { id, ref } = e.currentTarget.dataset;
        this.requestCancelConfirmation(Number(id), ref);
      });
    });
  }

  requestRoomStatusConfirmation(roomId, roomNo, newStatus) {
    this.app.openConfirmationModal({
      title: `Confirm Room ${roomNo} Status Change`,
      message: `Change Room ${roomNo} status to ${newStatus}? This updates the live hotel inventory immediately.`,
      confirmLabel: `Set ${newStatus}`,
      isDanger: false,
      onConfirm: async () => {
        await api.updateRoomStatus(roomId, newStatus);
        this.app.showToast(`Room ${roomNo} status updated to ${newStatus}.`, 'success');
        await this.app.refreshData();
      },
    });
  }

  requestCheckInConfirmation(bookingId, bookingRef, roomNo) {
    this.app.openConfirmationModal({
      title: `Confirm Guest Check-In (${bookingRef})`,
      message: `Check in reservation ${bookingRef} into Room ${roomNo}? This transitions the booking to CHECKED_IN and marks Room ${roomNo} as OCCUPIED.`,
      confirmLabel: 'Confirm Check-In',
      isDanger: false,
      onConfirm: async () => {
        const res = await api.checkIn(bookingId);
        this.app.showToast(`Checked in ${bookingRef} (Room ${res.room_no} now OCCUPIED).`, 'success');
        await this.app.refreshData();
      },
    });
  }

  requestCheckOutConfirmation(bookingId, bookingRef, roomNo) {
    this.app.openConfirmationModal({
      title: `Confirm Guest Check-Out (${bookingRef})`,
      message: `Check out reservation ${bookingRef} from Room ${roomNo}? This completes the stay, marks Room ${roomNo} as DIRTY, and schedules housekeeping.`,
      confirmLabel: 'Confirm Check-Out',
      isDanger: false,
      onConfirm: async () => {
        await api.checkOut(bookingId);
        this.app.showToast(`Checked out ${bookingRef} (Room ${roomNo} marked DIRTY).`, 'success');
        await this.app.refreshData();
      },
    });
  }

  requestCancelConfirmation(bookingId, bookingRef) {
    this.app.openConfirmationModal({
      title: `Cancel Reservation ${bookingRef}`,
      message: `Are you sure you want to cancel reservation ${bookingRef}? Cancellation fees and refund amounts will be calculated according to hotel policy.`,
      confirmLabel: 'Confirm Cancellation',
      isDanger: true,
      onConfirm: async () => {
        const res = await api.cancelReservation(bookingId);
        this.app.showToast(
          `Cancelled ${bookingRef}. Refund: $${res.refund_amount} (Fee: $${res.cancellation_fee}).`,
          'success'
        );
        await this.app.refreshData();
      },
    });
  }
}
