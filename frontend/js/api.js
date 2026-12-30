// HTTP API client for the Hotel Receptionist FastAPI backend.

class ApiService {
  constructor(baseUrl = '') {
    this.baseUrl = baseUrl;
    this.token = localStorage.getItem('pms_auth_token') || null;
    this.currentRole = localStorage.getItem('pms_role') || 'receptionist';
  }

  setAuthToken(token, role) {
    this.token = token;
    this.currentRole = role;
    if (token) {
      localStorage.setItem('pms_auth_token', token);
      localStorage.setItem('pms_role', role);
    } else {
      localStorage.removeItem('pms_auth_token');
      localStorage.removeItem('pms_role');
    }
  }

  getHeaders(customHeaders = {}) {
    const headers = {
      'Content-Type': 'application/json',
      ...customHeaders,
    };
    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }
    return headers;
  }

  async request(endpoint, options = {}) {
    const url = `${this.baseUrl}${endpoint}`;
    const config = {
      ...options,
      headers: this.getHeaders(options.headers),
    };

    const response = await fetch(url, config);
    const data = await response.json();

    if (!response.ok) {
      const errorMsg = data.error?.message || data.detail || `Request failed (${response.status})`;
      const err = new Error(errorMsg);
      err.status = response.status;
      err.details = data.error || data;
      throw err;
    }

    return data.data !== undefined ? data.data : data;
  }

  async authenticate(role = 'receptionist', actorId = null, customerId = 1) {
    const aid = actorId || `staff_${role}_${Math.floor(Math.random() * 1000)}`;
    const payload = {
      actor_id: aid,
      role: role,
      customer_id: role === 'guest' ? customerId : null,
    };

    const res = await this.request('/api/v1/auth/token', {
      method: 'POST',
      body: JSON.stringify(payload),
    });

    if (res && res.access_token) {
      this.setAuthToken(res.access_token, role);
    }
    return res;
  }

  async getRooms(status = null, roomType = null) {
    const params = new URLSearchParams();
    if (status) params.append('status', status);
    if (roomType) params.append('room_type', roomType);
    return this.request(`/api/v1/rooms?${params.toString()}`);
  }

  async checkAvailability(checkIn, checkOut, guests = 2, roomType = null) {
    const params = new URLSearchParams({
      check_in: checkIn,
      check_out: checkOut,
      guests: guests.toString(),
    });
    if (roomType) params.append('room_type', roomType);
    return this.request(`/api/v1/rooms/availability?${params.toString()}`);
  }

  async updateRoomStatus(roomId, newStatus) {
    return this.request(`/api/v1/operations/rooms/${roomId}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status: newStatus }),
    });
  }

  async getReservations(status = null, customerId = null) {
    const params = new URLSearchParams();
    if (status) params.append('status', status);
    if (customerId) params.append('customer_id', customerId.toString());
    params.append('limit', '500');
    return this.request(`/api/v1/reservations?${params.toString()}`);
  }

  async cancelReservation(bookingId, reason = 'Cancelled via Front Desk PMS') {
    const params = new URLSearchParams({ reason });
    return this.request(`/api/v1/reservations/${bookingId}/cancel?${params.toString()}`, {
      method: 'POST',
    });
  }

  async checkIn(bookingId, roomId = null) {
    return this.request('/api/v1/operations/check-in', {
      method: 'POST',
      body: JSON.stringify({ booking_id: bookingId, room_id: roomId }),
    });
  }

  async checkOut(bookingId) {
    return this.request('/api/v1/operations/check-out', {
      method: 'POST',
      body: JSON.stringify({ booking_id: bookingId }),
    });
  }

  async getDailyReport(reportDate = null) {
    const params = reportDate ? `?report_date=${reportDate}` : '';
    return this.request(`/api/v1/operations/daily-report${params}`);
  }

  async sendChatMessage(message, threadId = null, customerId = 1) {
    return this.request('/api/v1/chat', {
      method: 'POST',
      body: JSON.stringify({
        message,
        thread_id: threadId,
        customer_id: customerId,
      }),
    });
  }

  async submitApproval(threadId, approvalId, decision = 'APPROVE', reason = null) {
    const params = new URLSearchParams({ thread_id: threadId });
    return this.request(`/api/v1/chat/approve?${params.toString()}`, {
      method: 'POST',
      body: JSON.stringify({
        approval_id: approvalId,
        decision,
        reason,
      }),
    });
  }

  async getVoiceStatus() {
    return this.request('/api/v1/voice/status');
  }

  async transcribeAudio(audioBlob, filename = 'recording.webm') {
    const formData = new FormData();
    formData.append('file', audioBlob, filename);
    const headers = {};
    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }
    const response = await fetch(`${this.baseUrl}/api/v1/voice/transcribe`, {
      method: 'POST',
      headers,
      body: formData,
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error?.message || data.detail || `Transcription failed (${response.status})`);
    }
    return data.data !== undefined ? data.data : data;
  }

  async synthesizeSpeech(text, voice = null, speed = 1.0) {
    const response = await fetch(`${this.baseUrl}/api/v1/voice/synthesize`, {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify({ text, voice, speed }),
    });
    if (!response.ok) {
      let msg = `Speech synthesis failed (${response.status})`;
      try {
        const errData = await response.json();
        msg = errData.error?.message || errData.detail || msg;
      } catch (_) {
        // ignore JSON parse failure on binary error
      }
      throw new Error(msg);
    }
    return response.blob();
  }
}

export const api = new ApiService();
