import { expect, type Page } from '@playwright/test'
import type { ApiDashboard, ApiOccupancy, ApiReservationRequest, ApiSettings } from '../src/api/types'

const counts = {
  total: 1, available: 1, occupied: 0, reserved: 0, unavailable: 0, occupancy_percentage: '0',
}
const settings: ApiSettings = {
  facility_name: 'Skyline Autonomous Hub with a deliberately long facility name',
  facility_address: '13 Skyline, Chicago, 60611',
  operating_hours: '24/7',
  hourly_rate: '4.20',
  daily_max_rate: '28.00',
  grace_period_minutes: 15,
  ev_surcharge: '0.60',
  high_occupancy_alert: true,
  reservation_overstay_alert: true,
  space_fault_alert: true,
}
const dashboard: ApiDashboard = {
  facility_name: settings.facility_name,
  snapshot_time: '2026-11-25T14:24:00',
  counts,
  rate_trend: '0/1 occupied',
  active_sessions: 0,
  overstay_sessions: 0,
  high_occupancy_alert_armed: true,
  above_high_occupancy_threshold: false,
  reservation_overstay_alert_armed: true,
  space_fault_alert_armed: true,
}
const occupancy: ApiOccupancy = {
  counts,
  zones: [],
  spots: [{
    spot_id: 'bay-p202', code: 'P-202', floor_code: 'P2', zone_id: 'z-p2n',
    zone_code: 'P2-N', zone_name: 'Deck P2 North', bay_class: 'EV Fast 150kW',
    status: 'available', hourly_rate: '4.80', maintenance_reason: null,
    plate_number: null, session_id: null, reservation_id: null, reserved_until: null,
  }],
}

// Eight pending plus eight reviewed requests exercise the full displayed queue.
const requests: ApiReservationRequest[] = Array.from({ length: 16 }, (_, index) => ({
  id: `browser-request-${index}`,
  plate_number: `BROWSER-${index}`,
  bay_class: 'EV Fast 150kW',
  starts_at: '2026-11-25T15:00:00',
  ends_at: '2026-11-25T17:00:00',
  duration_minutes: 120,
  status: index < 8 ? 'Pending' : 'Rejected',
  reservation_id: null,
  spot_code: null,
  decided_at: index < 8 ? null : '2026-11-25T14:24:00',
}))

/** Only HTTP fixtures: real React, styles, layout, focus, scroll and pointer input.
 * Every /api request is intercepted; no backend or database is used.
 */
export async function mockFacility(page: Page, role: 'admin' | 'employee' = 'admin') {
  let signedIn = true
  const unexpectedRequests: string[] = []
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  const endpoints: Record<string, unknown> = {
    dashboard, occupancy, settings,
    reservations: { items: [] },
    sessions: { items: [] },
    'gate-activity': { items: [], total: 0, limit: 20, offset: 0 },
    'analytics/occupancy': { has_history: false, points: [] },
    'reservation-requests': { items: requests },
  }
  await page.route((url) => url.pathname.startsWith('/api/'), async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (path === '/api/auth/me' && request.method() === 'GET') {
      await route.fulfill({
        status: signedIn ? 200 : 401,
        json: signedIn
          ? { user: { id: 'browser-user', email: `${role}@parkify.demo`,
            full_name: 'Browser Demo', role, is_active: true } }
          : { error: { code: 'unauthenticated', message: 'Authentication is required.' } },
      })
      return
    }
    if (path === '/api/auth/logout' && request.method() === 'POST') {
      signedIn = false
      await route.fulfill({ status: 204 })
      return
    }
    const endpoint = path.replace(/^\/api\/facilities\/[^/]+\//, '')
    if (request.method() === 'GET' && endpoint in endpoints) {
      await route.fulfill({ json: endpoints[endpoint] })
      return
    }
    unexpectedRequests.push(`${request.method()} ${path}`)
    await route.fulfill({ status: 500, json: { error: { message: 'Unexpected test request' } } })
  })
  return () => {
    expect(unexpectedRequests).toEqual([])
    expect(errors).toEqual([])
  }
}
