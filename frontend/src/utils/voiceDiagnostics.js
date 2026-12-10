/** Write opt-in, text-only voice diagnostics to the browser console. Audio is never included. */
export function logVoiceDiagnostic(event, details = {}, now = new Date()) {
  console.info("[HealthWise voice]", {
    timestamp: now.toISOString(),
    event,
    ...details,
  });
}
