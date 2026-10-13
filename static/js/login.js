/**
 * UH Billing System — Login Page Controller
 */

function fillDemo(username, password) {
  const u = document.getElementById('login-username');
  const p = document.getElementById('login-password');
  if (u && p) {
    u.value = username;
    p.value = password;
    showToast(`Filled credentials for ${username}!`, 'info');
  }
}
