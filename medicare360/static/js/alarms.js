(() => {
  let soundEnabled = false;
  let audioContext = null;
  const seen = new Set();
  const enable = document.getElementById("enableSound");
  const state = document.getElementById("soundState");

  function beep() {
    if (!soundEnabled) return;
    try {
      audioContext = audioContext || new (window.AudioContext || window.webkitAudioContext)();
      const oscillator = audioContext.createOscillator();
      const gain = audioContext.createGain();
      oscillator.type = "sine";
      oscillator.frequency.value = 880;
      gain.gain.value = 0.08;
      oscillator.connect(gain); gain.connect(audioContext.destination);
      oscillator.start();
      setTimeout(() => { oscillator.stop(); }, 450);
    } catch (e) { console.warn("Audio unavailable", e); }
  }

  if (enable) enable.addEventListener("click", async () => {
    soundEnabled = true;
    try {
      audioContext = audioContext || new (window.AudioContext || window.webkitAudioContext)();
      await audioContext.resume();
      state.textContent = "Sound enabled";
      enable.textContent = "Sound enabled ✓";
    } catch (e) {
      state.textContent = "Browser audio unavailable";
    }
  });

  async function checkDue() {
    try {
      const response = await fetch("/api/due", { credentials: "same-origin" });
      if (!response.ok) return;
      const items = await response.json();
      const urgent = items.filter(item => item.status === "Due" || item.status === "Missed");
      const newItems = urgent.filter(item => !seen.has(item.id));
      if (newItems.length) {
        newItems.forEach(item => seen.add(item.id));
        beep();
        if ("Notification" in window && Notification.permission === "granted") {
          newItems.forEach(item => new Notification(`${item.status}: ${item.medicine}`, {
            body: `${item.full_name} • Scheduled ${item.scheduled_time}`
          }));
        }
      }
    } catch (e) { console.debug("Reminder check unavailable", e); }
  }
  checkDue();
  setInterval(checkDue, 15000);
})();