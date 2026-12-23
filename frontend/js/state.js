// Observable client state store for PMS views, calendar schedule, and assistant session.

const now = new Date();

class StateStore {
  constructor() {
    this.listeners = new Set();
    this.state = {
      rooms: [],
      reservations: [],
      dailyReport: null,
      isLoading: true,
      loadError: null,
      theme: localStorage.getItem('pms_theme') || 'dark',
      currentRole: localStorage.getItem('pms_role') || 'receptionist',
      calendarYear: now.getFullYear(),
      calendarMonth: now.getMonth(),
      selectedDate: null,
      chatMessages: [
        {
          id: 'welcome-msg',
          sender: 'agent',
          text: 'Grand Hotel HK Front Desk Assistant ready. Ask to check room availability, book a room, review hotel policies, or process check-ins. Every critical operation pauses for your confirmation.',
          toolsCalled: [],
          timestamp: now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        },
      ],
      activeThreadId: `th-pms-${Math.random().toString(36).substring(2, 9)}`,
      pendingApproval: null,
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

  addChatMessage(message) {
    const chatMessages = [
      ...this.state.chatMessages,
      {
        id: `msg-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        ...message,
      },
    ];
    this.setState({ chatMessages });
  }

  setPendingApproval(approval) {
    this.setState({ pendingApproval: approval });
  }

  clearPendingApproval() {
    this.setState({ pendingApproval: null });
  }

  setFilters(partialFilters) {
    this.setState({
      filters: { ...this.state.filters, ...partialFilters },
    });
  }
}

export const store = new StateStore();
