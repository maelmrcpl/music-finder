const phone = !!window.matchMedia?.('(hover: none) and (pointer: coarse)').matches
const safari = /^((?!chrome|chromium|android).)*safari/i.test(navigator.userAgent)
/** Sur téléphone et dans Safari, le lecteur intégré de Spotify s'en tient aux extraits, même connecté. */
export const excerptsOnly = phone || safari
