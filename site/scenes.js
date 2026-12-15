// Drives the home page scenes. Plain JS, no libraries.
// For every scene it sets --sp (0 to 1, progress through the track) and --enter (0 to 1, how far it has
// come in), and toggles .is-in while the stage fills the screen. Scenes that are hidden (the day set in
// dark mode and the other way round) are never visible, so a theme change needs no extra code.
// With reduced motion every scene is marked in view and settled at the midpoint.
(function () {
  var scenes = [].slice.call(document.querySelectorAll('.pstop .scene'));
  if (!scenes.length) return;
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduce) {
    scenes.forEach(function (s) {
      s.classList.add('is-in');
      s.style.setProperty('--sp', '0.5');
      s.style.setProperty('--enter', '1');
    });
    return;
  }
  if (!('IntersectionObserver' in window)) {
    scenes.forEach(function (s) { s.classList.add('is-in'); s.style.setProperty('--enter', '1'); });
    return;
  }
  var visible = new Set();
  var queued = false;
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (en) {
      if (en.isIntersecting) visible.add(en.target); else visible.delete(en.target);
    });
    tick();
  }, { rootMargin: '10% 0px 10% 0px' });
  function tick() {
    if (queued) return;
    queued = true;
    requestAnimationFrame(function () {
      queued = false;
      var vh = window.innerHeight;
      visible.forEach(function (s) {
        var r = s.getBoundingClientRect();
        var on = r.top < vh * 0.45 && r.bottom > vh * 0.55;
        s.style.setProperty('--sp', Math.max(0, Math.min(1, -r.top / (r.height - vh))).toFixed(4));
        s.style.setProperty('--enter', Math.max(0, Math.min(1, (vh - r.top) / vh)).toFixed(4));
        s.classList.toggle('is-in', on);
      });
    });
  }
  scenes.forEach(function (s) { io.observe(s); });
  window.addEventListener('scroll', tick, { passive: true });
  window.addEventListener('resize', tick);
  tick();
})();
