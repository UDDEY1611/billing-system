/**
 * UH Billing System — Bluetooth (Web Bluetooth API)
 *
 * Works in Chrome / Edge on Windows, macOS, Android, Linux.
 * Requires HTTPS or localhost. Only talks to BLE (Low Energy) devices.
 * Classic Bluetooth devices (headphones, speakers, older printers)
 * are blocked by the browser and will NOT appear.
 */
console.log('[bluetooth.js] loaded');

(function () {
  var STORAGE = 'uh-bt-devices';
  var SERIAL_SERVICES = [
    // Common BLE thermal printer service UUIDs
    '000018f0-0000-1000-8000-00805f9b34fb',  // Standard printer service
    '0000ff00-0000-1000-8000-00805f9b34fb',  // Common Chinese printer
    '49535343-fe7d-4ae5-8fa9-9fafd205e455',  // Microchip transparent UART
    'e7810a71-73ae-499d-8c15-faa9aef0c3f2',  // HM-10 BLE Serial
    '0000ffe0-0000-1000-8000-00805f9b34fb',  // HM-11 BLE Serial
    '6e400001-b5a3-f393-e0a9-e50e24dcca9e',  // Nordic UART
  ];

  function getSaved() {
    try { return JSON.parse(localStorage.getItem(STORAGE) || '[]'); }
    catch (e) { return []; }
  }
  function saveList(list) {
    try { localStorage.setItem(STORAGE, JSON.stringify(list)); } catch (e) {}
  }

  function el(id) { return document.getElementById(id); }

  function setStatus(text, kind) {
    var s = el('bt-status');
    if (!s) return;
    s.textContent = text;
    s.className = 'banner ' + (kind || 'info');
  }

  function renderSupport() {
    var s = el('bt-support');
    if (!s) return;
    if (!navigator.bluetooth) {
      var onHttp = location.protocol !== 'https:' &&
                   location.hostname !== 'localhost' &&
                   location.hostname !== '127.0.0.1';
      if (onHttp) {
        s.className = 'banner warn';
        s.innerHTML = '&#9888; Web Bluetooth needs <b>HTTPS</b> or <b>localhost</b>. Open the local app on your PC (http://127.0.0.1:8001) to use Bluetooth.';
      } else {
        s.className = 'banner err';
        s.innerHTML = '&#10007; This browser doesn\'t support Web Bluetooth. Use <b>Chrome</b> or <b>Edge</b> on Windows / macOS / Android.';
      }
      return false;
    }
    s.className = 'banner ok';
    s.innerHTML = '&#10003; Web Bluetooth is available. Click <b>Connect a device</b> to open the picker.';
    return true;
  }

  function renderSaved() {
    var wrap = el('bt-saved');
    if (!wrap) return;
    var list = getSaved();
    if (!list.length) {
      wrap.innerHTML = '<div style="padding:14px;text-align:center;color:var(--text-dim,#94a3b8);font-size:12.5px;border:1px dashed rgba(148,163,184,.3);border-radius:10px;">No devices saved yet.</div>';
      return;
    }
    function esc(v) {
      var d = document.createElement('div');
      d.textContent = v == null ? '' : String(v);
      return d.innerHTML;
    }
    wrap.innerHTML = list.map(function (d, i) {
      return '<div style="padding:12px;border:1px solid rgba(148,163,184,.25);border-radius:10px;background:rgba(255,255,255,.03);margin-bottom:8px;">'
        + '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;">'
          + '<div style="min-width:0;flex:1;">'
            + '<div style="font-weight:700;font-size:13.5px;color:var(--text-strong,#fff);word-break:break-word;">' + esc(d.name || 'Bluetooth device') + '</div>'
            + '<div style="font-size:11px;color:var(--text-dim,#94a3b8);margin-top:2px;word-break:break-all;">id: ' + esc((d.id || '').substring(0, 20)) + '</div>'
            + (d.services && d.services.length
                ? '<div style="font-size:10.5px;color:var(--text-dim,#94a3b8);margin-top:4px;">services: ' + d.services.length + '</div>'
                : '')
          + '</div>'
          + '<div style="display:flex;flex-direction:column;gap:6px;flex-shrink:0;">'
            + '<button type="button" data-test="' + i + '" style="padding:5px 10px;background:#d2691e;color:#fff;border:none;border-radius:6px;font-size:11.5px;font-weight:700;cursor:pointer;font-family:inherit;white-space:nowrap;">Test print</button>'
            + '<button type="button" data-forget="' + i + '" style="padding:5px 10px;background:transparent;color:#fca5a5;border:1px solid rgba(239,68,68,.4);border-radius:6px;font-size:11.5px;font-weight:700;cursor:pointer;font-family:inherit;">Forget</button>'
          + '</div>'
        + '</div>'
      + '</div>';
    }).join('');

    wrap.querySelectorAll('[data-forget]').forEach(function (b) {
      b.addEventListener('click', function () {
        var l = getSaved();
        l.splice(parseInt(b.dataset.forget, 10), 1);
        saveList(l);
        renderSaved();
      });
    });
    wrap.querySelectorAll('[data-test]').forEach(function (b) {
      b.addEventListener('click', function () {
        var i = parseInt(b.dataset.test, 10);
        var dev = getSaved()[i];
        if (!dev) return;
        testPrint(dev, b);
      });
    });
  }

  // ---- connect (picker) ----
  async function connect() {
    if (!navigator.bluetooth) {
      alert('Web Bluetooth not available. Use Chrome or Edge over HTTPS / localhost.');
      return;
    }
    try {
      setStatus('Opening device picker…', 'warn');
      var device = await navigator.bluetooth.requestDevice({
        acceptAllDevices: true,
        optionalServices: SERIAL_SERVICES,
      });
      if (!device) { setStatus('No device selected.', 'info'); return; }

      setStatus('Connecting to ' + (device.name || 'device') + '…', 'warn');

      // Try GATT connect
      var services = [];
      try {
        var server = await device.gatt.connect();
        var svcs = await server.getPrimaryServices();
        services = svcs.map(function (s) { return s.uuid; });
        setStatus('Connected to ' + (device.name || 'device'), 'ok');
      } catch (gattErr) {
        console.warn('[bt] GATT connect:', gattErr);
        setStatus('Saved ' + (device.name || 'device') + ' (could not open GATT)', 'warn');
      }

      // Save
      var list = getSaved();
      list = list.filter(function (d) { return d.id !== device.id; });
      list.push({
        name: device.name || 'Bluetooth device',
        id: device.id,
        services: services,
        savedAt: Date.now(),
      });
      saveList(list);
      renderSaved();

      device.addEventListener('gattserverdisconnected', function () {
        console.log('[bt] disconnected:', device.name);
      });
    } catch (err) {
      console.warn('[bt]', err);
      if (err.name === 'NotFoundError') {
        setStatus('No device selected.', 'info');
      } else if (err.name === 'SecurityError') {
        setStatus('Bluetooth blocked. Page must be HTTPS or localhost.', 'err');
      } else if (err.name === 'NotSupportedError') {
        setStatus('Bluetooth not supported on this device.', 'err');
      } else {
        setStatus('Error: ' + err.message, 'err');
      }
    }
  }

  // ---- test print ----
  async function testPrint(dev, btn) {
    btn.disabled = true;
    var old = btn.textContent;
    btn.textContent = 'Sending…';

    var ESC = String.fromCharCode(0x1B);
    var GS  = String.fromCharCode(0x1D);
    var text =
      ESC + '@' +                                // init
      ESC + 'a' + String.fromCharCode(1) +       // center
      GS  + '!' + String.fromCharCode(0x11) +    // double size
      'UH BILLING SYSTEM\n' +
      GS  + '!' + String.fromCharCode(0) +       // normal
      'Printer test\n' +
      new Date().toLocaleString() + '\n' +
      '--------------------------------\n' +
      'If you can read this, the\n' +
      'connection works.\n\n\n';

    try {
      var device = await navigator.bluetooth.requestDevice({ acceptAllDevices: true, optionalServices: SERIAL_SERVICES });
      // user re-picks the device (browser security requires it)
      var server = await device.gatt.connect();
      var svcs = await server.getPrimaryServices();

      var wrote = false;
      for (var i = 0; i < svcs.length && !wrote; i++) {
        var chars = await svcs[i].getCharacteristics();
        for (var j = 0; j < chars.length; j++) {
          var ch = chars[j];
          if (ch.properties.write || ch.properties.writeWithoutResponse) {
            var bytes = new TextEncoder().encode(text);
            await ch.writeValue(bytes);
            wrote = true;
            break;
          }
        }
      }
      if (wrote) {
        btn.textContent = '\u2713 Sent';
        setStatus('Test print sent to ' + (device.name || 'device'), 'ok');
      } else {
        btn.textContent = 'No writable char';
        setStatus('Device has no writable characteristic — not a printer.', 'warn');
      }
    } catch (e) {
      console.warn('[bt] test print:', e);
      btn.textContent = '\u2717 Failed';
      setStatus('Test failed: ' + e.message, 'err');
    }
    setTimeout(function () { btn.textContent = old; btn.disabled = false; }, 2500);
  }

  // ---- wire up ----
  document.addEventListener('DOMContentLoaded', function () {
    var ok = renderSupport();
    renderSaved();
    var btn = el('bt-connect-btn');
    if (btn) btn.addEventListener('click', connect);
  });
})();
