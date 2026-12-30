// Renders monochromatic KPI cards, analytics bar & donut charts, calendar, live activity, rooms grid, and bookings table.

import { api } from '../api.js?v=20261229a';
import { store } from '../state.js?v=20261229a';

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
        <div class="kpi-card"><span class="kpi-label">Loading hotel metrics...</span></div>
      `;
      return;
    }

    const roomsById = new Map(rooms.map((r) => [r.room_id, r]));
    const totalRooms = rooms.length || 23;
    const availableRooms = rooms.filter((r) => r.status === 'AVAILABLE').length;
    const occupiedRooms = rooms.filter((r) => r.status === 'OCCUPIED').length;
    const attentionRooms = rooms.filter((r) =>
      ['DIRTY', 'CLEANING', 'MAINTENANCE'].includes(r.status)
    ).length;
    const occupancyPct = Math.round((occupiedRooms / totalRooms) * 100);

    const activeReservations = reservations.filter((r) => r.status !== 'CANCELLED');
    const reservedCount = reservations.filter((r) => r.status === 'RESERVED').length;
    const checkedInCount = reservations.filter((r) => r.status === 'CHECKED_IN').length;
    const confirmedRevenue = activeReservations.reduce((sum, r) => {
      const nb = normalizeBooking(r, roomsById);
      return sum + (nb.estimatedTotal || 0);
    }, 0);

    container.innerHTML = `
      <div class="kpi-card tint-brass">
        <div class="kpi-card-top">
          <span class="kpi-label">Occupancy Rate</span>
          <div class="kpi-icon-tile" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M3 7v11m0-4h18m0 4v-8a2 2 0 0 0-2-2H9v6" />
              <circle cx="6" cy="11" r="1" />
            </svg>
          </div>
        </div>
        <div class="kpi-value">${occupancyPct}%</div>
        <div class="kpi-footer">
          <span class="kpi-meta">${occupiedRooms} of ${totalRooms} rooms occupied</span>
          <button type="button" class="kpi-link-btn" data-kpi-action="occupied">View</button>
        </div>
      </div>

      <div class="kpi-card tint-emerald">
        <div class="kpi-card-top">
          <span class="kpi-label">Scheduled Arrivals</span>
          <div class="kpi-icon-tile" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <rect x="3" y="4" width="18" height="18" rx="2" />
              <line x1="16" y1="2" x2="16" y2="6" />
              <line x1="8" y1="2" x2="8" y2="6" />
              <line x1="3" y1="10" x2="21" y2="10" />
            </svg>
          </div>
        </div>
        <div class="kpi-value">${reservedCount}</div>
        <div class="kpi-footer">
          <span class="kpi-meta">${availableRooms} clean rooms ready</span>
          <button type="button" class="kpi-link-btn" data-kpi-action="arrivals">View</button>
        </div>
      </div>

      <div class="kpi-card tint-steel">
        <div class="kpi-card-top">
          <span class="kpi-label">Booked Revenue (HKD)</span>
          <div class="kpi-icon-tile" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="12" y1="1" x2="12" y2="23" />
              <path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6" />
            </svg>
          </div>
        </div>
        <div class="kpi-value">$${confirmedRevenue.toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}</div>
        <div class="kpi-footer">
          <span class="kpi-meta">${checkedInCount} in-house &bull; ${activeReservations.length} active</span>
          <button type="button" class="kpi-link-btn" data-kpi-action="rates">Quote</button>
        </div>
      </div>

      <div class="kpi-card tint-rose">
        <div class="kpi-card-top">
          <span class="kpi-label">Housekeeping Queue</span>
          <div class="kpi-icon-tile" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="9" />
              <line x1="12" y1="8" x2="12" y2="12" />
              <line x1="12" y1="16" x2="12.01" y2="16" />
            </svg>
          </div>
        </div>
        <div class="kpi-value">${attentionRooms}</div>
        <div class="kpi-footer">
          <span class="kpi-meta">Dirty, cleaning, or maintenance</span>
          <button type="button" class="kpi-link-btn" data-kpi-action="housekeeping">View</button>
        </div>
      </div>
    `;

    container.querySelectorAll('.kpi-link-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const action = btn.dataset.kpiAction;
        if (action === 'occupied') {
          this.app.navigateWithFilter('page-rooms', { roomStatus: 'OCCUPIED', roomType: '', roomSearch: '' });
        } else if (action === 'arrivals') {
          this.app.navigateWithFilter('page-bookings', { reservationStatus: 'RESERVED', reservationRoomType: '', reservationSearch: '' });
        } else if (action === 'rates') {
          this.app.switchPage('page-rates');
        } else if (action === 'housekeeping') {
          this.app.navigateWithFilter('page-rooms', { roomStatus: 'DIRTY', roomType: '', roomSearch: '' });
        }
      });
    });
  }

  renderDashboardCalendarAndOverview(state) {
    this.renderAnalyticsRow(state);
    this.renderCalendarPanel(state);
    this.renderOverviewRightColumn(state);
  }

  renderAnalyticsRow(state) {
    const container = document.getElementById('dashboard-analytics-row');
    if (!container) return;

    const { rooms, reservations } = state;
    const totalRooms = rooms.length || 23;
    const occupiedRooms = rooms.filter((r) => r.status === 'OCCUPIED').length;
    const availableRooms = rooms.filter((r) => r.status === 'AVAILABLE').length;
    const housekeepingRooms = rooms.filter((r) => r.status === 'DIRTY' || r.status === 'CLEANING').length;
    const maintenanceRooms = rooms.filter((r) => r.status === 'MAINTENANCE').length;

    const activeCount = reservations.filter((r) => r.status !== 'CANCELLED').length;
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
      const ciHeight = Math.max(Math.round((ciCount / maxDayVal) * 114), 6);
      const coHeight = Math.max(Math.round((coCount / maxDayVal) * 114), 6);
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

    // Room Status Snapshot Donut (radius=52, circumference=326.73)
    const C = 326.73;
    const roomSegs = [
      { label: 'Occupied', count: occupiedRooms, color: 'var(--chart-occupied)' },
      { label: 'Available', count: availableRooms, color: 'var(--chart-available)' },
      { label: 'Housekeeping', count: housekeepingRooms, color: 'var(--chart-housekeeping)' },
      { label: 'Maintenance', count: maintenanceRooms, color: 'var(--chart-maintenance)' },
    ];
    let offset = 0;
    const donutCircles = roomSegs
      .map((s) => {
        if (s.count === 0) return '';
        const len = (s.count / totalRooms) * C;
        const dashArray = `${len.toFixed(2)} ${(C - len).toFixed(2)}`;
        const dashOffset = (-offset).toFixed(2);
        offset += len;
        return `<circle cx="70" cy="70" r="52" fill="transparent" stroke="${s.color}" stroke-width="15" stroke-dasharray="${dashArray}" stroke-dashoffset="${dashOffset}" transform="rotate(-90 70 70)" />`;
      })
      .join('');

    const legendRows = roomSegs
      .map((s) => {
        const pct = Math.round((s.count / totalRooms) * 100);
        return `
          <div class="snapshot-legend-row">
            <span class="legend-item">
              <span class="legend-swatch" style="background-color: ${s.color};"></span>
              <span>${s.label}</span>
            </span>
            <span class="snapshot-legend-nums">
              <strong>${s.count}</strong>
              <span class="snapshot-pct">${pct}%</span>
            </span>
          </div>
        `;
      })
      .join('');

    container.innerHTML = `
      <div class="panel-card">
        <div class="panel-header">
          <div>
            <h2 class="panel-title">Weekly Check-Ins vs. Check-Outs</h2>
            <p class="panel-subtitle">Distribution of non-cancelled reservations by day of week</p>
          </div>
        </div>
        <div class="chart-headline">
          <span class="chart-big-num">${activeCount}</span>
          <span class="chart-big-sub">active bookings across ${totalRooms} rooms</span>
        </div>
        <div class="chart-legend-row">
          <span class="legend-item">
            <span class="legend-swatch" style="background-color: var(--chart-checkin);"></span>
            <span>Check-Ins</span>
          </span>
          <span class="legend-item">
            <span class="legend-swatch" style="background-color: var(--chart-checkout);"></span>
            <span>Check-Outs</span>
          </span>
        </div>
        <div class="bar-columns-grid" role="img" aria-label="Check-in and check-out volume by weekday">
          ${barsHtml}
        </div>
      </div>

      <div class="panel-card">
        <div class="panel-header">
          <div>
            <h2 class="panel-title">Room Status Snapshot</h2>
            <p class="panel-subtitle">Live inventory breakdown</p>
          </div>
        </div>
        <div class="snapshot-donut-layout">
          <svg class="snapshot-ring-svg" width="140" height="140" viewBox="0 0 140 140" role="img" aria-label="Room status distribution chart">
            <circle cx="70" cy="70" r="52" fill="transparent" stroke="var(--bg-elevated)" stroke-width="15" />
            ${donutCircles}
            <text x="70" y="65" text-anchor="middle" fill="var(--text-muted)" font-size="10" font-weight="600">Total Rooms</text>
            <text x="70" y="84" text-anchor="middle" fill="var(--text-primary)" font-family="var(--font-display)" font-size="22" font-weight="700">${totalRooms}</text>
          </svg>
          <div class="snapshot-legend-list">
            ${legendRows}
          </div>
        </div>
      </div>
    `;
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
    const roomsById = new Map(rooms.map((r) => [r.room_id, r]));

    // 1. Recent Front Desk Activity (latest 4 real reservations by bookingId desc)
    const recentItems = [...reservations]
      .sort((a, b) => (b.booking_id ?? b.id ?? 0) - (a.booking_id ?? a.id ?? 0))
      .slice(0, 4)
      .map((r) => normalizeBooking(r, roomsById));

    const activityHtml =
      recentItems.length === 0
        ? `<div class="state-box"><h4>No recent reservations</h4><p>New reservations will appear here automatically.</p></div>`
        : recentItems
            .map((nb) => {
              const badgeClass = `badge-${nb.status.toLowerCase()}`;
              const guestLabel = nb.customerName || `Guest #${nb.customerId}`;
              const initials = guestLabel
                .split(/\s+/)
                .slice(0, 2)
                .map((w) => w[0] || '')
                .join('')
                .toUpperCase();
              return `
                <div class="activity-item">
                  <div class="activity-item-left">
                    <span class="activity-avatar" aria-hidden="true">${escapeHtml(initials || 'BK')}</span>
                    <div>
                      <div class="activity-title">${escapeHtml(guestLabel)} &bull; Room ${escapeHtml(nb.roomNo)}</div>
                      <div class="activity-meta">Booking ${escapeHtml(nb.displayId)} &bull; ${escapeHtml(nb.checkIn)} to ${escapeHtml(nb.checkOut)}</div>
                    </div>
                  </div>
                  <span class="status-badge ${badgeClass}">${escapeHtml(nb.status)}</span>
                </div>
              `;
            })
            .join('');

    // 2. Floor Readiness Breakdown (real rooms grouped by floor, clickable to filter Room List)
    const floorMap = new Map();
    rooms.forEach((r) => {
      const floorKey = r.floor ?? Math.floor(parseInt(r.room_no, 10) / 100) ?? 1;
      if (!floorMap.has(floorKey)) {
        floorMap.set(floorKey, { floor: floorKey, total: 0, available: 0, occupied: 0 });
      }
      const entry = floorMap.get(floorKey);
      entry.total += 1;
      if (r.status === 'AVAILABLE') entry.available += 1;
      if (r.status === 'OCCUPIED') entry.occupied += 1;
    });
    const floors = [...floorMap.values()].sort((a, b) => a.floor - b.floor);

    const floorsHtml =
      floors.length === 0
        ? `<p class="panel-subtitle">Waiting for room inventory data...</p>`
        : floors
            .map((f) => {
              const readyPct = Math.round((f.available / Math.max(f.total, 1)) * 100);
              return `
                <button type="button" class="floor-row-btn" data-floor="${f.floor}">
                  <div class="floor-row-top">
                    <span class="floor-row-name">Floor ${f.floor}</span>
                    <span class="floor-row-stats">${f.available}/${f.total} ready &bull; ${readyPct}%</span>
                  </div>
                  <div class="progress-track" role="progressbar" aria-valuenow="${readyPct}" aria-valuemin="0" aria-valuemax="100" aria-label="Floor ${f.floor} readiness">
                    <div class="progress-fill" style="width: ${readyPct}%;"></div>
                  </div>
                </button>
              `;
            })
            .join('');

    container.innerHTML = `
      <div class="panel-card">
        <div class="panel-header">
          <div>
            <h2 class="panel-title">Recent Front Desk Activity</h2>
            <p class="panel-subtitle">Latest reservation records from hotel_hk</p>
          </div>
          <button type="button" class="kpi-link-btn" id="jump-to-bookings-btn">View all</button>
        </div>
        <div class="activity-feed">${activityHtml}</div>
      </div>

      <div class="panel-card">
        <div class="panel-header">
          <div>
            <h2 class="panel-title">Floor Readiness</h2>
            <p class="panel-subtitle">Click any floor to filter Room Inventory</p>
          </div>
          <button type="button" class="kpi-link-btn" id="jump-to-rooms-btn">All rooms</button>
        </div>
        <div class="floor-list">${floorsHtml}</div>
      </div>
    `;

    document.getElementById('jump-to-bookings-btn')?.addEventListener('click', () => {
      this.app.switchPage('page-bookings');
    });
    document.getElementById('jump-to-rooms-btn')?.addEventListener('click', () => {
      this.app.navigateWithFilter('page-rooms', { roomStatus: '', roomType: '', roomSearch: '' });
    });
    container.querySelectorAll('.floor-row-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const floor = btn.dataset.floor;
        this.app.navigateWithFilter('page-rooms', {
          roomStatus: '',
          roomType: '',
          roomSearch: `floor ${floor}`,
        });
      });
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

    const TYPE_ORDER = ['SINGLE', 'STANDARD', 'DELUXE', 'SUITE', 'EXECUTIVE_SUITE'];
    const TYPE_DESCRIPTIONS = {
      SINGLE: 'Compact solo accommodation with essential work desk',
      STANDARD: 'Comfortable stay for couples or business travellers',
      DELUXE: 'Spacious layout with elevated finishes and lounge seating',
      SUITE: 'Separate living area, priority service, and panoramic views',
      EXECUTIVE_SUITE: 'Flagship suite with executive lounge access and dining space',
    };

    const groupedMap = new Map();
    filtered.forEach((room) => {
      const key = room.room_type || 'STANDARD';
      if (!groupedMap.has(key)) {
        groupedMap.set(key, []);
      }
      groupedMap.get(key).push(room);
    });

    const sortedTypes = [...groupedMap.keys()].sort((a, b) => {
      const ia = TYPE_ORDER.indexOf(a);
      const ib = TYPE_ORDER.indexOf(b);
      return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
    });

    const isStaff = state.currentRole === 'receptionist' || state.currentRole === 'manager';
    const today = new Date();
    const twoDays = new Date(today);
    twoDays.setDate(today.getDate() + 2);
    const ciIso = toIsoDate(today.getFullYear(), today.getMonth(), today.getDate());
    const coIso = toIsoDate(twoDays.getFullYear(), twoDays.getMonth(), twoDays.getDate());

    container.innerHTML = sortedTypes
      .map((typeKey) => {
        const typeRooms = groupedMap.get(typeKey);
        const displayName = typeKey
          .toLowerCase()
          .replace(/_/g, ' ')
          .replace(/\b\w/g, (c) => c.toUpperCase());
        const desc = TYPE_DESCRIPTIONS[typeKey] || 'Assigned automatically at check-in';

        const availCount = typeRooms.filter((r) => r.status === 'AVAILABLE').length;
        const occCount = typeRooms.filter((r) => r.status === 'OCCUPIED').length;
        const hkCount = typeRooms.filter((r) => r.status === 'DIRTY' || r.status === 'CLEANING').length;
        const maintCount = typeRooms.filter((r) => r.status === 'MAINTENANCE').length;

        const prices = typeRooms.map((r) => parseFloat(r.base_price)).filter((n) => !Number.isNaN(n));
        const minPrice = prices.length ? Math.min(...prices) : 0;
        const maxPrice = prices.length ? Math.max(...prices) : 0;
        const priceLabel =
          minPrice === maxPrice ? `$${minPrice.toFixed(0)}` : `$${minPrice.toFixed(0)}-$${maxPrice.toFixed(0)}`;

        const maxOcc = Math.max(...typeRooms.map((r) => Number(r.max_occupancy) || 2));
        const floors = [...new Set(typeRooms.map((r) => r.floor))].sort((a, b) => a - b);
        const floorText =
          floors.length > 1 ? `Floors ${floors[0]}-${floors[floors.length - 1]}` : `Floor ${floors[0] ?? 1}`;

        const availBadgeClass = availCount > 0 ? 'badge-available' : 'badge-dirty';
        const availBadgeText = availCount > 0 ? `${availCount} Available` : 'None Ready';

        const staffUnitsHtml = isStaff
          ? `
            <details class="unit-drawer">
              <summary>Manage Individual Units (${typeRooms.length})</summary>
              <div class="unit-list">
                ${typeRooms
                  .map((r) => {
                    const bClass = `badge-${r.status.toLowerCase()}`;
                    const canClean = r.status === 'DIRTY';
                    const canReady = r.status === 'CLEANING';
                    return `
                      <div class="unit-row">
                        <span class="unit-row-info">
                          <strong>#${escapeHtml(r.room_no)}</strong>
                          <span style="color: var(--text-muted);">F${escapeHtml(r.floor)}</span>
                        </span>
                        <div class="action-btn-group">
                          <span class="status-badge ${bClass}">${escapeHtml(r.status)}</span>
                          ${
                            canClean
                              ? `<button type="button" class="btn btn-compact clean-room-btn" data-id="${r.room_id}" data-no="${escapeHtml(r.room_no)}">Clean</button>`
                              : ''
                          }
                          ${
                            canReady
                              ? `<button type="button" class="btn btn-success btn-compact ready-room-btn" data-id="${r.room_id}" data-no="${escapeHtml(r.room_no)}">Ready</button>`
                              : ''
                          }
                        </div>
                      </div>
                    `;
                  })
                  .join('')}
              </div>
            </details>
          `
          : '';

        return `
          <article class="room-card" data-room-type="${escapeHtml(typeKey)}">
            <div class="room-card-top">
              <div>
                <h3 class="room-card-title">${escapeHtml(displayName)}</h3>
                <span class="room-card-category">${escapeHtml(desc)}</span>
              </div>
              <span class="status-badge ${availBadgeClass}">${escapeHtml(availBadgeText)}</span>
            </div>

            <div class="room-specs">
              <div>
                <span class="room-spec-label">Inventory</span>
                <span class="room-spec-val">${availCount} of ${typeRooms.length} ready</span>
              </div>
              <div>
                <span class="room-spec-label">Capacity</span>
                <span class="room-spec-val">Up to ${maxOcc} Guests</span>
              </div>
              <div>
                <span class="room-spec-label">Location</span>
                <span class="room-spec-val">${escapeHtml(floorText)}</span>
              </div>
              <div>
                <span class="room-spec-label">Assignment</span>
                <span class="room-spec-val">Auto-assigned at check-in</span>
              </div>
            </div>

            <div class="status-breakdown-row">
              ${occCount > 0 ? `<span class="status-badge badge-occupied">${occCount} Occupied</span>` : ''}
              ${hkCount > 0 ? `<span class="status-badge badge-cleaning">${hkCount} Housekeeping</span>` : ''}
              ${maintCount > 0 ? `<span class="status-badge badge-maintenance">${maintCount} Maintenance</span>` : ''}
            </div>

            <div class="room-card-bottom">
              <div>
                <span class="room-rate-val">${priceLabel}</span>
                <span class="room-rate-unit">HKD / night</span>
              </div>
              <div class="action-btn-group">
                <button
                  type="button"
                  class="btn btn-primary btn-compact book-type-btn"
                  data-type="${escapeHtml(displayName)}"
                  data-guests="${Math.min(maxOcc, 2)}"
                  data-in="${ciIso}"
                  data-out="${coIso}"
                >
                  Book ${escapeHtml(displayName)}
                </button>
              </div>
            </div>

            ${staffUnitsHtml}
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

    container.querySelectorAll('.book-type-btn').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        const { type, guests, in: ci, out: co } = e.currentTarget.dataset;
        this.app.openChatAndSend(`Book a ${type} room for ${guests} guests from ${ci} to ${co}.`);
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
