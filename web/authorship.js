(function () {
    // Timeline: face forward -> eyes light up -> right paw rises -> name tips.
    // After the intro, a pointer in the paw's reach triggers two swats/second.
    const EYES = [
      { track: '.mp-eye-track-l', cx: 39, cy: 57 },
      { track: '.mp-eye-track-r', cx: 67, cy: 57 }
    ];
    const IDLE_EYE_OFFSET = 2.4;
    const SWAT_PERIOD = 500;
    const REACTION_FREEZE_MS = (2 + .55) * SWAT_PERIOD;
    const REACTION_HOLD_MS = 1000;
    const REACTION_EYE_SIZES = [9, 15, 22];
    const SHOULDER = { x: 28, y: 145 };
    const TUCKED = { x: 28, y: 193 };
    const PAW_RISE_MS = 800;
    const GUARD = { x: -9, y: 113 };
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

    // Perimeter glow + eye breathing: one shared wave, driven by JS instead
    // of CSS keyframes, so leaving mid-cycle can decay from wherever the
    // wave actually was instead of snapping to 0 or restarting.
    const GLOW_PERIOD = 3200;   // ms, full attack+decay cycle once synced
    const EYE_FADE_MS = 1400;   // eyes reach full amplitude before the first
                                 // peak (1600ms in), so they are in sync by
                                 // the time the first decay begins
    const RELEASE_MS = 1300;    // smooth fade-to-0 after pointerleave
    const EYE_SPECS = [
      { sel: '.mp-eye-l', x0: 38, y0: 56, x1: 35.5, y1: 53.5 },
      { sel: '.mp-eye-r', x0: 66, y0: 56, x1: 63.5, y1: 53.5 }
    ];

    document.querySelectorAll('.mp-signature').forEach(function (sig) {
      const svg = sig.querySelector('.mp-signature__mark');
      if (!svg) return;
      // Pointer events bind to the static outer zone, not the plaque
      // itself (which is the thing that visually lifts), so a stationary
      // cursor is never nudged out of hover by the plaque's own transform.
      const zone = sig.closest('.mp-signature-zone') || sig;
      const tracks = EYES.map(function (e) {
        return { el: svg.querySelector(e.track), cx: e.cx, cy: e.cy };
      });
      const foreleg = svg.querySelector('.mp-cat--foreleg-silhouette');
      const pawHead = svg.querySelector('.mp-cat--paw-head');
      const elbowJoint = svg.querySelector('.mp-cat--elbow-joint');
      const shoulderRound = svg.querySelector('.mp-cat--shoulder-round');
      const name = sig.querySelector('.mp-signature__name');
      const contact = sig.querySelector('.mp-signature__contact');
      const glowEl = sig.querySelector('.mp-signature__glow');
      const imprint = sig.querySelector('.mp-signature__imprint');
      const eyeSpecs = EYE_SPECS.map(function (e) {
        return { el: svg.querySelector(e.sel), x0: e.x0, y0: e.y0, x1: e.x1, y1: e.y1 };
      });
      const timers = [];
      let hovering = false;
      let awake = false;
      let ready = false;
      let hunting = false;
      let pointer = null;
      let paw = { x: TUCKED.x, y: TUCKED.y };
      let pawRiseStart = null;
      let pawRiseFrom = { x: TUCKED.x, y: TUCKED.y };
      let pawRisen = false;
      let planted = false;
      let nameAngle = 0;
      let nameVelocity = 0;
      let frameId = 0;
      let lastFrame = 0;
      let swatStarted = 0;
      let glowState = 'idle'; // 'idle' | 'running' | 'releasing'
      let glowStart = 0;
      let releaseStart = 0;
      let releaseFromGlow = 0;
      let releaseFromEye = 0;
      let reaction = null;

      function schedule(fn, ms) {
        timers.push(window.setTimeout(fn, ms));
      }

      function toSvg(clientX, clientY) {
        const rect = svg.getBoundingClientRect();
        if (!rect.width || !rect.height) return null;
        return {
          x: (clientX - rect.left) * 240 / rect.width,
          y: (clientY - rect.top) * 275 / rect.height
        };
      }

      function nameContact() {
        // An actual marker inside the rotating word. Its screen position is
        // the physical point on which the paw rests, even while it tips.
        const rect = contact.getBoundingClientRect();
        return toSvg(rect.left + rect.width / 2, rect.top + rect.height / 2);
      }

      function mix(a, b, t) { return a + (b - a) * t; }
      function mixPoint(a, b, t) {
        return { x: mix(a.x, b.x, t), y: mix(a.y, b.y, t) };
      }
      function easeOut(t) { return 1 - Math.pow(1 - t, 3); }
      function smoothstep(t) { return t * t * (3 - 2 * t); }

      function glowFrame(now) {
        if (reduceMotion.matches) return { glow: 0, eye: 0 };
        if (glowState === 'running') {
          const elapsed = now - glowStart;
          const wave = (1 - Math.cos(2 * Math.PI * elapsed / GLOW_PERIOD)) / 2;
          const eyeFade = Math.min(1, elapsed / EYE_FADE_MS);
          return { glow: wave, eye: wave * eyeFade };
        }
        if (glowState === 'releasing') {
          const t = Math.min(1, (now - releaseStart) / RELEASE_MS);
          const factor = (1 + Math.cos(Math.PI * t)) / 2;
          if (t >= 1) glowState = 'idle';
          return { glow: releaseFromGlow * factor, eye: releaseFromEye * factor };
        }
        return { glow: 0, eye: 0 };
      }

      function startGlow() {
        if (glowState === 'running') return;
        glowState = 'running';
        glowStart = performance.now();
      }

      function releaseGlow() {
        if (glowState === 'idle') return;
        const current = glowFrame(performance.now());
        releaseFromGlow = current.glow;
        releaseFromEye = current.eye;
        releaseStart = performance.now();
        glowState = 'releasing';
      }

      function applyGlow(now) {
        const frame = glowFrame(now);
        if (glowEl) glowEl.style.opacity = reaction ? '1' : frame.glow.toFixed(3);
        eyeSpecs.forEach(function (spec) {
          if (!spec.el) return;
          if (hunting || reaction) {
            spec.el.style.filter = '';
            return;
          }
          const size = mix(2, 7, frame.eye);
          spec.el.setAttribute('x', mix(spec.x0, spec.x1, frame.eye).toFixed(2));
          spec.el.setAttribute('y', mix(spec.y0, spec.y1, frame.eye).toFixed(2));
          spec.el.setAttribute('width', size.toFixed(2));
          spec.el.setAttribute('height', size.toFixed(2));
          spec.el.style.filter = frame.eye > .01
            ? 'drop-shadow(0 0 ' + (1.5 * frame.eye).toFixed(2) + 'px rgba(255,215,122,' + frame.eye.toFixed(2) + ')) ' +
              'drop-shadow(0 0 ' + (4 * frame.eye).toFixed(2) + 'px rgba(255,183,52,' + frame.eye.toFixed(2) + '))'
            : '';
        });
      }

      function updateEyes(clientX, clientY) {
        const point = toSvg(clientX, clientY);
        if (!point) return;
        if (hunting || reaction) {
          // Move the TWO large red eyes together across the face instead of
          // rotating tiny pupils. Keep both eye discs inside the head.
          let ox = 20 * Math.tanh((point.x - 53) / 65);
          let oy = 20 * Math.tanh((point.y - 57) / 65);
          const ellipse = Math.hypot(ox / 20, oy / 19);
          if (ellipse > 1) { ox /= ellipse; oy /= ellipse; }
          tracks.forEach(function (t) {
            if (t.el) t.el.setAttribute('transform',
              'translate(' + ox.toFixed(2) + ',' + oy.toFixed(2) + ')');
          });
          return;
        }
        tracks.forEach(function (t) {
          if (!t.el) return;
          const dx = point.x - t.cx;
          const dy = point.y - t.cy;
          const len = Math.hypot(dx, dy) || 1;
          const dist = Math.min(IDLE_EYE_OFFSET, len * 0.18);
          const ox = dx / len * dist;
          const oy = dy / len * dist;
          t.el.setAttribute('transform', 'translate(' + ox.toFixed(2) + ',' + oy.toFixed(2) + ')');
        });
      }

      function resetEyes() {
        tracks.forEach(function (t) {
          if (t.el) t.el.removeAttribute('transform');
        });
      }

      function isPointInReach(point) {
        const rect = svg.getBoundingClientRect();
        const badge = sig.getBoundingClientRect();
        // Match the broad blue rectangle: from the end of the name through
        // the whole cat and the empty space on the badge's right edge.
        return point.x >= Math.max(badge.left, rect.left - rect.width * .95) &&
          point.x <= badge.right &&
          point.y >= badge.top &&
          point.y <= badge.bottom;
      }

      function isInReach() {
        return !!(pointer && hovering && !reduceMotion.matches && isPointInReach(pointer));
      }

      function setHunting(next) {
        if (hunting === next) return;
        hunting = next;
        sig.classList.toggle('mp-signature--hunt', next);
        if (next) {
          planted = false;
          swatStarted = performance.now();
        }
        if (pointer) updateEyes(pointer.x, pointer.y);
      }

      function checkReach() {
        if (ready && !reaction) setHunting(isInReach());
      }

      function swatTarget() {
        const target = pointer && toSvg(pointer.x, pointer.y);
        if (!target) return GUARD;
        // Never clamp the cursor: the tip lands exactly on the real target.
        return target;
      }

      function renderPaw(x, y, rotation) {
        // A two-joint, width-preserving limb: fixed shoulder -> bent elbow ->
        // wrist -> rounded paw. It stays welded to the body for EVERY angle.
        // Only the viewer-left leg moves; the inner piano-side leg is static.
        const dx = x - SHOULDER.x;
        const dy = y - SHOULDER.y;
        const distance = Math.hypot(dx, dy) || 1;
        const ux = Math.hypot(dx, dy) < .001 ? -1 : dx / distance;
        const uy = Math.hypot(dx, dy) < .001 ? 0 : dy / distance;
        // A fixed, deep shoulder supplies the mass; the narrower FOREARM
        // lengthens with distance. The elbow never travels unboundedly out
        // of the chest, so the limb stays physically attached when reaching
        // high or backwards over the keys.
        const upperReach = Math.min(79, Math.max(11, distance * .42));
        const bend = Math.min(33, Math.max(8, distance * .18));
        // Front reaches lift the elbow over the keys; rear reaches fold it
        // down beside the body. One continuous rotation, no inside-out kink.
        const bendSide = .7 + .3 * Math.tanh(-dx / 45);
        const fold = Math.max(0, 1 - distance / 28);
        const elbow = {
          x: SHOULDER.x + ux * upperReach + uy * bend * bendSide - fold * 16,
          y: SHOULDER.y + uy * upperReach - ux * bend * bendSide + fold * 12
        };
        const upperLength = Math.hypot(elbow.x - SHOULDER.x, elbow.y - SHOULDER.y) || 1;
        const lowerLength = Math.hypot(x - elbow.x, y - elbow.y) || 1;
        const upperNormal = {
          x: -(elbow.y - SHOULDER.y) / upperLength,
          y: (elbow.x - SHOULDER.x) / upperLength
        };
        const lowerNormal = {
          x: -(y - elbow.y) / lowerLength,
          y: (x - elbow.x) / lowerLength
        };
        const normalSum = {
          x: upperNormal.x + lowerNormal.x,
          y: upperNormal.y + lowerNormal.y
        };
        const norm = Math.hypot(normalSum.x, normalSum.y);
        const jointNormal = norm < .15 ? lowerNormal : {
          x: normalSum.x / norm, y: normalSum.y / norm
        };
        const radians = rotation * Math.PI / 180;
        const wristNormal = {
          x: lowerNormal.x * Math.cos(radians) - lowerNormal.y * Math.sin(radians),
          y: lowerNormal.x * Math.sin(radians) + lowerNormal.y * Math.cos(radians)
        };
        const wrist = {
          x: x - (x - elbow.x) / lowerLength * 17,
          y: y - (y - elbow.y) / lowerLength * 17
        };
        const plus = function (p, n, w) {
          return { x: p.x + n.x * w, y: p.y + n.y * w };
        };
        // The contour disappears into the SAME two places in the chest in
        // every pose; it cannot pull free or open a gap at the shoulder.
        const shoulderUpper = { x: 13, y: 112 };
        const shoulderLower = { x: 76, y: 216 };
        const elbowUpper = plus(elbow, jointNormal, 16);
        const elbowLower = plus(elbow, jointNormal, -16);
        // The forearm narrows toward the wrist, followed by a rounded,
        // slightly broader paw rather than a pointed triangular hand.
        const wristUpper = plus(wrist, wristNormal, 9);
        const wristLower = plus(wrist, wristNormal, -9);
        const fmt = function (n) { return n.toFixed(1); };
        const coords = function (p) { return fmt(p.x) + ' ' + fmt(p.y); };
        const midpoint = function (a, b, t) { return mixPoint(a, b, t); };

        foreleg.setAttribute('d', [
          'M', coords(shoulderUpper),
          // Rounded muscular shoulder, not two straight sides of a triangle.
          'C', coords(plus(midpoint(shoulderUpper, elbowUpper, .28), jointNormal, 10)),
               coords(plus(midpoint(shoulderUpper, elbowUpper, .76), jointNormal, 4)), coords(elbowUpper),
          // Gently taper 32 units across the elbow to 18 at the wrist.
          'C', coords(plus(midpoint(elbowUpper, wristUpper, .31), lowerNormal, 3)),
               coords(midpoint(elbowUpper, wristUpper, .77)), coords(wristUpper),
          'C', coords(plus({ x: x - (x - wrist.x) * .34,
                            y: y - (y - wrist.y) * .34 }, wristNormal, 13)),
               coords(plus({ x: x, y: y }, wristNormal, 9)), fmt(x), fmt(y),
          'C', coords(plus({ x: x, y: y }, wristNormal, -10)),
               coords(plus({ x: x - (x - wrist.x) * .34,
                            y: y - (y - wrist.y) * .34 }, wristNormal, -12)), coords(wristLower),
          'C', coords(midpoint(wristLower, elbowLower, .34)),
               coords(plus(midpoint(wristLower, elbowLower, .79), lowerNormal, -3)), coords(elbowLower),
          'C', coords(plus(midpoint(elbowLower, shoulderLower, .3), jointNormal, -7)),
               coords(plus(midpoint(elbowLower, shoulderLower, .73), jointNormal, -10)), coords(shoulderLower),
          'Q', coords({ x: 40, y: 167 }), coords(shoulderUpper), 'Z'
        ].join(' '));
        // The pad surface follows the limb, including reaches behind the
        // cat. Its parent is the SVG's topmost painted group, never masked.
        if (elbowJoint) {
          elbowJoint.setAttribute('cx', fmt(elbow.x));
          elbowJoint.setAttribute('cy', fmt(elbow.y));
        }
        if (shoulderRound) {
          const upperDx = (elbow.x - SHOULDER.x) / upperLength;
          const upperDy = (elbow.y - SHOULDER.y) / upperLength;
          const upperAngle = Math.atan2(upperDy, upperDx) * 180 / Math.PI;
          const reachingLeft = Math.min(1, Math.max(0, -dx / 70));
          shoulderRound.setAttribute('rx', fmt(mix(33, 43, reachingLeft)));
          shoulderRound.setAttribute('ry', fmt(mix(24, 27, reachingLeft)));
          shoulderRound.setAttribute('transform', 'translate(' +
            fmt(SHOULDER.x + upperDx * 13) + ' ' +
            fmt(SHOULDER.y + upperDy * 13) + ') rotate(' + fmt(upperAngle) + ')');
        }
        if (pawHead) {
          const direction = Math.atan2(y - elbow.y, x - elbow.x) * 180 / Math.PI;
          pawHead.setAttribute('transform', 'translate(' + fmt(x) + ' ' + fmt(y) +
            ') rotate(' + fmt(direction) + ')');
        }
      }

      function springName(dt) {
        const target = awake && planted &&
          sig.classList.contains('mp-signature--lean') && !hunting && !reaction ? 3.8 : 0;
        if (reduceMotion.matches) {
          nameAngle = target;
          nameVelocity = 0;
        } else {
          const seconds = dt / 1000;
          nameVelocity += (target - nameAngle) * 175 * seconds;
          nameVelocity *= Math.exp(-9.3 * seconds);
          nameAngle += nameVelocity * seconds;
          if (Math.abs(target - nameAngle) < .008 && Math.abs(nameVelocity) < .06) {
            nameAngle = target;
            nameVelocity = 0;
          }
        }
        name.style.transform = 'rotate(' + nameAngle.toFixed(3) + 'deg)';
      }

      function renderReactionEyes(time) {
        if (!reaction) return;
        const elapsed = Math.max(0, Math.min(REACTION_FREEZE_MS, time - reaction.start));
        const index = Math.min(2, Math.floor(elapsed / SWAT_PERIOD));
        const phase = (elapsed - index * SWAT_PERIOD) / SWAT_PERIOD;
        // Match Touch: each hit makes the eyes larger, and that size remains
        // until the next hit. The third size holds through navigation.
        const size = phase >= .49 ? REACTION_EYE_SIZES[index] :
          (index ? REACTION_EYE_SIZES[index - 1] : 2);
        eyeSpecs.forEach(function (spec, i) {
          if (!spec.el) return;
          const center = EYES[i];
          spec.el.setAttribute('x', (center.cx - size / 2).toFixed(2));
          spec.el.setAttribute('y', (center.cy - size / 2).toFixed(2));
          spec.el.setAttribute('width', size.toFixed(2));
          spec.el.setAttribute('height', size.toFixed(2));
          spec.el.setAttribute('rx', (size / 2).toFixed(2));
          spec.el.setAttribute('ry', (size / 2).toFixed(2));
        });
      }

      function animate(time) {
        const dt = lastFrame ? Math.min(50, Math.max(1, time - lastFrame)) : 16;
        lastFrame = time;
        applyGlow(time);
        renderReactionEyes(time);
        const pawVisible = awake && sig.classList.contains('mp-signature--paw-visible');
        let goal = pawVisible ? (nameContact() || TUCKED) : TUCKED;
        let pawRotation = nameAngle;
        let strikeContact = null;

        if (reaction) {
          planted = false;
          pawRisen = true;
          if (reaction.near) {
            const elapsed = Math.max(0, Math.min(REACTION_FREEZE_MS, time - reaction.start));
            const index = Math.min(2, Math.floor(elapsed / SWAT_PERIOD));
            const phase = (elapsed - index * SWAT_PERIOD) / SWAT_PERIOD;
            const hit = reaction.hit;
            const raised = { x: hit.x - 7, y: hit.y - 38 };
            if (phase < .18) { goal = GUARD; pawRotation = -19; }
            else if (phase < .36) {
              goal = mixPoint(GUARD, raised, easeOut((phase - .18) / .18));
              pawRotation = -24;
            } else if (phase < .49) {
              const t = Math.pow((phase - .36) / .13, 2);
              goal = mixPoint(raised, hit, t); pawRotation = mix(-24, 18, t);
            } else if (index === 2 || phase < .55) {
              goal = hit; pawRotation = 18; strikeContact = hit;
            } else if (phase < .77) {
              const t = easeOut((phase - .55) / .22);
              goal = mixPoint(hit, GUARD, t); pawRotation = mix(18, -19, t);
            } else { goal = GUARD; pawRotation = -19; }
          } else {
            goal = TUCKED;
            pawRotation = 0;
          }
        } else if (hunting) {
          pawRisen = true;
          // A cat winds up beside its cheek, lifts its wrist above the toy,
          // then makes a short, sharp downward bat and retracts. 2 per second.
          const phase = ((time - swatStarted) % SWAT_PERIOD) / SWAT_PERIOD;
          const hit = swatTarget();
          const raised = { x: hit.x - 7, y: hit.y - 38 };
          if (phase < .18) {
            goal = GUARD;
            pawRotation = -19;
          } else if (phase < .36) {
            goal = mixPoint(GUARD, raised, easeOut((phase - .18) / .18));
            pawRotation = -24;
          } else if (phase < .49) {
            const t = Math.pow((phase - .36) / .13, 2);
            goal = mixPoint(raised, hit, t);
            pawRotation = mix(-24, 18, t);
          } else if (phase < .55) {
            goal = hit;
            pawRotation = 18;
            strikeContact = hit;
          } else if (phase < .77) {
            const t = easeOut((phase - .55) / .22);
            goal = mixPoint(hit, GUARD, t);
            pawRotation = mix(18, -19, t);
          } else {
            goal = GUARD;
            pawRotation = -19;
          }
          planted = false;
        } else if (pawVisible && goal && pawRisen) {
          // The weight of the paw begins tilting the name only on contact.
          const gap = Math.hypot(goal.x - paw.x, goal.y - paw.y);
          if (gap < 2) planted = true;
        } else {
          planted = false;
        }

        if (pawVisible && !hunting && !pawRisen && !reduceMotion.matches) {
          if (pawRiseStart === null) {
            pawRiseStart = time;
            pawRiseFrom = { x: paw.x, y: paw.y };
          }
          const progress = Math.min(1, (time - pawRiseStart) / PAW_RISE_MS);
          paw = mixPoint(pawRiseFrom, goal, smoothstep(progress));
          if (progress === 1) { pawRisen = true; planted = true; }
        } else {
          const smoothing = reduceMotion.matches ? 1 : Math.min(1, dt / (hunting || (reaction && reaction.near) ? 17 : 65));
          paw.x += (goal.x - paw.x) * smoothing;
          paw.y += (goal.y - paw.y) * smoothing;
        }
        if (strikeContact) {
          // At impact the very tip of the silhouette touches the exact
          // cursor position, with no one-frame smoothing offset.
          paw.x = strikeContact.x;
          paw.y = strikeContact.y;
        }

        springName(dt);
        if (planted && !hunting) {
          // Read the marker again AFTER the rotation: paw and name move as one.
          const movingContact = nameContact();
          if (movingContact) {
            paw.x = movingContact.x;
            paw.y = movingContact.y;
          }
          pawRotation = nameAngle;
        }
        renderPaw(paw.x, paw.y, pawRotation);

        // After leaving the plaque, keep the spring alive until the word has
        // finished its last small oscillation and the glow has fully decayed.
        if (!awake && nameAngle === 0 && nameVelocity === 0 && glowState === 'idle') {
          frameId = 0;
          lastFrame = 0;
          return;
        }
        frameId = window.requestAnimationFrame(animate);
      }

      function begin() {
        if (reaction) return;
        startGlow();
        if (awake) return;
        awake = true;
        pawRiseStart = null;
        pawRisen = reduceMotion.matches;
        sig.classList.add('mp-signature--awake');
        if (!frameId) {
          lastFrame = 0;
          frameId = window.requestAnimationFrame(animate);
        }

        if (reduceMotion.matches) {
          sig.classList.add('mp-signature--eyes-on', 'mp-signature--paw-visible', 'mp-signature--lean');
          ready = true;
          return;
        }
        schedule(function () { sig.classList.add('mp-signature--eyes-on'); }, 680);
        schedule(function () { sig.classList.add('mp-signature--paw-visible'); }, 1030);
        schedule(function () { sig.classList.add('mp-signature--lean'); }, 1370);
        schedule(function () { ready = true; checkReach(); }, 1900);
      }

      function stop() {
        if (reaction) return;
        releaseGlow();
        if (!awake) return;
        awake = false;
        pawRiseStart = null;
        pawRisen = false;
        ready = false;
        hunting = false;
        pointer = null;
        planted = false;
        timers.forEach(function (id) { window.clearTimeout(id); });
        timers.length = 0;
        sig.classList.remove('mp-signature--awake', 'mp-signature--eyes-on',
          'mp-signature--paw-visible', 'mp-signature--lean', 'mp-signature--hunt');
        resetEyes();
        // Do not cancel the frame: the name must finish wobbling after exit.
      }

      function activate(clientX, clientY, showImprint) {
        if (reaction) return;
        const badge = sig.getBoundingClientRect();
        const point = { x: clientX, y: clientY };
        const near = isPointInReach(point);
        const hit = toSvg(clientX, clientY) || GUARD;
        const x = Math.max(0, Math.min(sig.offsetWidth - 1,
          (clientX - badge.left) * sig.offsetWidth / badge.width));
        const y = Math.max(0, Math.min(sig.offsetHeight - 1,
          (clientY - badge.top) * sig.offsetHeight / badge.height));

        timers.forEach(function (id) { window.clearTimeout(id); });
        timers.length = 0;
        hunting = false;
        ready = false;
        awake = true;
        planted = false;
        pawRisen = true;
        sig.classList.remove('mp-signature--hunt', 'mp-signature--lean');
        sig.classList.add('mp-signature--awake', 'mp-signature--eyes-on',
          'mp-signature--paw-visible', 'mp-signature--reacting');
        sig.classList.toggle('mp-signature--reacting-near', near);
        if (imprint) {
          imprint.style.setProperty('--imprint-x', (x - 8.3).toFixed(1) + 'px');
          imprint.style.setProperty('--imprint-y', (y - 1.3).toFixed(1) + 'px');
        }
        sig.classList.toggle('mp-signature--imprinted', showImprint);
        reaction = { near: near, hit: hit, start: performance.now() };
        updateEyes(clientX, clientY);
        if (!frameId) {
          lastFrame = 0;
          frameId = window.requestAnimationFrame(animate);
        }
        schedule(function () {
          window.location.assign(sig.href);
        }, REACTION_FREEZE_MS + REACTION_HOLD_MS);
      }

      zone.addEventListener('pointerenter', function (ev) {
        if (ev.pointerType === 'touch' || reaction) return;
        hovering = true;
        pointer = { x: ev.clientX, y: ev.clientY };
        begin();
        updateEyes(ev.clientX, ev.clientY);
      });
      zone.addEventListener('pointermove', function (ev) {
        if (ev.pointerType === 'touch' || reaction) return;
        pointer = { x: ev.clientX, y: ev.clientY };
        updateEyes(ev.clientX, ev.clientY);
        checkReach();
      });
      zone.addEventListener('pointerleave', function () {
        if (reaction) return;
        hovering = false;
        pointer = null;
        setHunting(false);
        releaseGlow();
        if (!sig.matches(':focus-visible')) stop();
        else resetEyes();
      });
      sig.addEventListener('focus', begin);
      sig.addEventListener('blur', function () {
        if (!hovering) stop();
      });
      sig.addEventListener('click', function (ev) {
        if (reaction) { ev.preventDefault(); return; }
        if (reduceMotion.matches || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
        ev.preventDefault();
        ev.stopPropagation();
        const badge = sig.getBoundingClientRect();
        activate(ev.detail === 0 ? badge.left + badge.width / 2 : ev.clientX,
          ev.detail === 0 ? badge.top + badge.height / 2 : ev.clientY,
          ev.detail !== 0);
      });
      sig.addEventListener('keydown', function (ev) {
        if (ev.key !== ' ') return;
        ev.preventDefault();
        if (reduceMotion.matches) { window.location.assign(sig.href); return; }
        const badge = sig.getBoundingClientRect();
        activate(badge.left + badge.width / 2, badge.top + badge.height / 2, false);
      });
    });
  })();
