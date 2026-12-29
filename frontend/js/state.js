// Observable client state store for PMS views, calendar schedule, notifications, and per-role chat sessions.

const now = new Date();

const ROLE_WELCOME = {
  receptionist:
    'Receptionist Assistant ready. Check today\'s arrivals, look up any reservation, process check-ins/check-outs, or update room housekeeping status.',
  manager:
    'Manager Assistant ready. Review occupancy, daily arrivals, reservations, housekeeping, or maintenance across all rooms.',
  guest:
    'Welcome to Grand Hotel HK. Ask about room availability, rates, hotel facilities, or book a stay. Every booking asks for your confirmation first.',
};

function createRoleSession(role) {
  return {
    threadId: `th-${role}-${Math.random().toString(36).substring(2, 9)}`,
    pendingApproval: null,
    messages: [
      {
        id: `welcome-${role}`,
        sender: 'agent',
        text: ROLE_WELCOME[role] || ROLE_WELCOME.receptionist,
        toolsCalled: [],
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      },
    ],
  };
}

class StateStore {
  constructor() {
    this.listeners = new Set();
    const initialRole = localStorage.getItem('pms_role') || 'receptionist';
    const chatSessions = {
      receptionist: createRoleSession('receptionist'),
      manager: createRoleSession('manager'),
      guest: createRoleSession('guest'),
    };
    const activeSession = chatSessions[initialRole] || chatSessions.receptionist;
    const readNotificationIdsByRole = {
      receptionist: new Set(),
      manager: new Set(),
      guest: new Set(),
    };

    this.state = {
      rooms: [],
      reservations: [],
      dailyReport: null,
      isLoading: true,
      loadError: null,
      theme: localStorage.getItem('pms_theme') || 'dark',
      currentRole: initialRole,
      currentCustomerId: 1,
      calendarYear: now.getFullYear(),
      calendarMonth: now.getMonth(),
      selectedDate: null,
      chatSessions,
      chatMessages: activeSession.messages,
      activeThreadId: activeSession.threadId,
      pendingApproval: activeSession.pendingApproval,
      readNotificationIdsByRole,
      readNotificationIds: readNotificationIdsByRole[initialRole] || new Set(),
      knownBookingIds: null,
      filters: {
        roomStatus: '',
        roomType: '',
        roomSearch: '',
        reservationStatus: '',
        reservationRoomType: '',
        reservationSearch: '',
      },
    };
  }

  getState() {
    return this.state;
  }

  setState(partialState) {
    this.state = { ...this.state, ...partialState };
    this.listeners.forEach((cb) => cb(this.state));
  }

  subscribe(callback) {
    this.listeners.add(callback);
    return () => this.listeners.delete(callback);
  }

  switchRole(newRole) {
    const sessions = { ...this.state.chatSessions };
    if (!sessions[newRole]) {
      sessions[newRole] = createRoleSession(newRole);
    }
    const readByRole = { ...this.state.readNotificationIdsByRole };
    if (!readByRole[newRole]) {
      readByRole[newRole] = new Set();
    }
    const target = sessions[newRole];
    this.setState({
      currentRole: newRole,
      chatSessions: sessions,
      chatMessages: target.messages,
      activeThreadId: target.threadId,
      pendingApproval: target.pendingApproval,
      readNotificationIdsByRole: readByRole,
      readNotificationIds: readByRole[newRole],
    });
  }

  addChatMessage(message) {
    const role = this.state.currentRole;
    const nextMessages = [
      ...this.state.chatMessages,
      {
        id: `msg-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        ...message,
      },
    ];
    const chatSessions = {
      ...this.state.chatSessions,
      [role]: {
        ...this.state.chatSessions[role],
        messages: nextMessages,
      },
    };
    this.setState({ chatSessions, chatMessages: nextMessages });
  }

  setPendingApproval(approval) {
    const role = this.state.currentRole;
    const chatSessions = {
      ...this.state.chatSessions,
      [role]: {
        ...this.state.chatSessions[role],
        pendingApproval: approval,
      },
    };
    this.setState({ chatSessions, pendingApproval: approval });
  }

  clearPendingApproval() {
    this.setPendingApproval(null);
  }

  markNotificationsRead(ids) {
    const role = this.state.currentRole;
    const nextSet = new Set(this.state.readNotificationIds);
    ids.forEach((id) => nextSet.add(id));
    const readNotificationIdsByRole = {
      ...this.state.readNotificationIdsByRole,
      [role]: nextSet,
    };
    this.setState({ readNotificationIdsByRole, readNotificationIds: nextSet });
  }

  setFilters(partialFilters) {
    this.setState({
      filters: { ...this.state.filters, ...partialFilters },
    });
  }
}

export const store = new StateStore();
