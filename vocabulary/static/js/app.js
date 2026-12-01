function getCookie(name) {
  const value = `; ${document.cookie}`;
  const parts = value.split(`; ${name}=`);
  if (parts.length === 2) return parts.pop().split(';').shift();
}

window.csrfToken = getCookie('csrftoken');

window.speakWord = function speakWord(text, lang) {
  if (!window.speechSynthesis || !text) return;
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = lang || 'en-US';
  window.speechSynthesis.speak(utter);
};

window.postJSON = async function postJSON(url, payload) {
  const res = await fetch(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': window.csrfToken,
    },
    body: JSON.stringify(payload),
  });
  return res.json();
};

window.createTimer = function createTimer() {
  const started = Date.now();
  return {
    seconds() {
      return Math.max(1, Math.round((Date.now() - started) / 1000));
    },
  };
};

document.addEventListener('DOMContentLoaded', () => {
  const sidebar = document.getElementById('sidebar');
  const backdrop = document.getElementById('sidebarBackdrop');
  const toggle = document.getElementById('sidebarToggle');

  function closeSidebar() {
    sidebar?.classList.remove('open');
    backdrop?.classList.remove('show');
  }

  toggle?.addEventListener('click', () => {
    sidebar?.classList.toggle('open');
    backdrop?.classList.toggle('show');
  });
  backdrop?.addEventListener('click', closeSidebar);

  document.querySelectorAll('[data-speak]').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      window.speakWord(btn.getAttribute('data-speak'));
    });
  });

  // Auto-hide toasts
  document.querySelectorAll('.toast-item').forEach((el) => {
    setTimeout(() => {
      el.style.opacity = '0';
      el.style.transition = 'opacity .3s ease';
      setTimeout(() => el.remove(), 300);
    }, 4200);
  });
});
