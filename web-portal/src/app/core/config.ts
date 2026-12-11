// One place for settings. Change apiBaseUrl here to point the portal at another backend.
export const APP_CONFIG = {
  apiBaseUrl: 'https://carelink-api-orjq.onrender.com',
  // Roles allowed to use the web portal. Patients use the Android app.
  portalRoles: ['caregiver', 'coordinator', 'admin'] as const,
};
