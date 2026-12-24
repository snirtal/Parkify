import { describe, expect, it } from 'vitest'
import { FACILITY_REFRESH_MS, facilityRefreshWarning } from './liveRefresh'

describe('live facility refresh', () => {
  it('reloads facility data every two seconds', () => {
    expect(FACILITY_REFRESH_MS).toBe(2000)
  })

  it('warns that displayed data may be stale after a failed refresh', () => {
    expect(facilityRefreshWarning(new Error('The server could not be reached.'))).toBe(
      'Could not refresh facility data: The server could not be reached. Displayed information may be out of date.',
    )
  })
})
