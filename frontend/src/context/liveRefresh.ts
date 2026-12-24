/** How often the open facility pages reload from the API. */
export const FACILITY_REFRESH_MS = 2000

/** Shown when a later reload fails and the last successful snapshot is still on screen. */
export function facilityRefreshWarning(error: unknown): string {
  const detail =
    typeof error === 'string' && error
      ? error
      : error instanceof Error && error.message
        ? error.message
        : 'The facility could not be refreshed.'
  return `Could not refresh facility data: ${detail} Displayed information may be out of date.`
}
