import {
	isSceneStorageKey,
	type ScenePreferences as Preferences,
	readScenePreferences,
	scenePreferenceEvent,
	type Weather,
} from "./scene-preferences";

type Color = [number, number, number];
type Light = {
	hour: number;
	brightness: number;
	saturation: number;
	tint: Color;
	tintStrength: number;
	sun: Color;
	glow: number;
	x: number;
	y: number;
	windows: number;
	// 0 in daytime, 1 at night; drives night-specific tint, mist and warm window light.
	night: number;
};

// The endpoints match so the local clock passes midnight smoothly.
const lights: Light[] = [
	{
		hour: 0,
		brightness: 0.84,
		saturation: 0.92,
		tint: [118, 146, 222],
		tintStrength: 0.16,
		sun: [120, 166, 248],
		glow: 0.1,
		x: 68,
		y: 8,
		windows: 0,
		night: 1,
	},
	{
		hour: 5,
		brightness: 0.85,
		saturation: 0.91,
		tint: [130, 154, 214],
		tintStrength: 0.14,
		sun: [228, 182, 158],
		glow: 0.1,
		x: 16,
		y: 30,
		windows: 0.4,
		night: 0.8,
	},
	{
		hour: 7,
		brightness: 0.97,
		saturation: 1.0,
		tint: [249, 199, 159],
		tintStrength: 0.16,
		sun: [255, 199, 147],
		glow: 0.24,
		x: 18,
		y: 24,
		windows: 0.08,
		night: 0,
	},
	{
		hour: 10,
		brightness: 1.05,
		saturation: 1.02,
		tint: [239, 246, 255],
		tintStrength: 0.07,
		sun: [255, 239, 210],
		glow: 0.22,
		x: 38,
		y: -12,
		windows: 0,
		night: 0,
	},
	{
		hour: 13,
		brightness: 1.08,
		saturation: 1.03,
		tint: [234, 245, 255],
		tintStrength: 0.05,
		sun: [255, 246, 225],
		glow: 0.25,
		x: 57,
		y: -20,
		windows: 0,
		night: 0,
	},
	{
		hour: 16,
		brightness: 1.0,
		saturation: 0.98,
		tint: [255, 225, 193],
		tintStrength: 0.11,
		sun: [255, 215, 168],
		glow: 0.27,
		x: 78,
		y: 8,
		windows: 0.02,
		night: 0,
	},
	{
		hour: 18.5,
		brightness: 0.89,
		saturation: 1.05,
		tint: [255, 175, 128],
		tintStrength: 0.26,
		sun: [255, 157, 91],
		glow: 0.48,
		x: 94,
		y: 35,
		windows: 0.22,
		night: 0,
	},
	{
		hour: 20.5,
		brightness: 0.85,
		saturation: 0.92,
		tint: [118, 148, 224],
		tintStrength: 0.16,
		sun: [120, 166, 248],
		glow: 0.1,
		x: 68,
		y: 8,
		windows: 0,
		night: 1,
	},
	{
		hour: 24,
		brightness: 0.84,
		saturation: 0.92,
		tint: [118, 146, 222],
		tintStrength: 0.16,
		sun: [120, 166, 248],
		glow: 0.1,
		x: 68,
		y: 8,
		windows: 0,
		night: 1,
	},
];

const weatherLight: Record<
	Weather,
	{
		brightness: number;
		saturation: number;
		sun: number;
		veil: number;
		color: Color;
	}
> = {
	sunny: {
		brightness: 1.04,
		saturation: 1.02,
		sun: 1.2,
		veil: 0,
		color: [255, 244, 222],
	},
	cloudy: {
		brightness: 0.94,
		saturation: 0.87,
		sun: 0.27,
		veil: 0.13,
		color: [162, 182, 201],
	},
	"light-rain": {
		brightness: 0.9,
		saturation: 0.86,
		sun: 0.34,
		veil: 0.1,
		color: [134, 165, 192],
	},
	"heavy-rain": {
		brightness: 0.73,
		saturation: 0.73,
		sun: 0.08,
		veil: 0.22,
		color: [104, 135, 169],
	},
	snow: {
		brightness: 1.01,
		saturation: 0.76,
		sun: 0.35,
		veil: 0.17,
		color: [192, 213, 233],
	},
};

// Wind speed multiplier for the fabric and hair layers, per weather.
const weatherWind: Record<Weather, { speed: number; gust: number }> = {
	sunny: { speed: 0.9, gust: 0.72 },
	cloudy: { speed: 0.96, gust: 0.9 },
	"light-rain": { speed: 1, gust: 1 },
	"heavy-rain": { speed: 1.3, gust: 1.25 },
	snow: { speed: 0.85, gust: 0.72 },
};

function updateSceneLight(scene: HTMLElement, preferences: Preferences) {
	const now = new Date();
	const fixedHours = { day: 13, dusk: 18.5, night: 23 };
	const hour =
		preferences.time === "auto"
			? now.getHours() + now.getMinutes() / 60 + now.getSeconds() / 3600
			: fixedHours[preferences.time];
	const end = lights.findIndex((setting) => setting.hour > hour);
	const a = lights[Math.max(0, end - 1)];
	const b = lights[end < 0 ? lights.length - 1 : end];
	const progress = Math.min(
		1,
		Math.max(0, (hour - a.hour) / (b.hour - a.hour)),
	);
	const t = progress * progress * (3 - 2 * progress);
	const mix = (x: number, y: number) => x + (y - x) * t;
	const weather = weatherLight[preferences.weather];
	const set = (name: string, value: string) =>
		scene.style.setProperty(name, value);
	const nightness = mix(a.night, b.night);
	const tintStrength = mix(a.tintStrength, b.tintStrength);
	const shadeStrength =
		(0.13 +
			(1 - mix(a.brightness, b.brightness)) * 0.25 +
			(preferences.weather === "heavy-rain" ? 0.08 : 0)) *
		(1 - nightness * 0.45);
	const shadeColor = [30 / 255, 49 / 255, 78 / 255];
	// Tint and shade are multiplied on the art. Their effect is expressed as
	// alpha of a dark-blue vignette so the full-screen layer needs no blend mode.
	const tintFactor = a.tint.map((channel, i) => {
		const tint = mix(channel, b.tint[i]) / 255;
		return 1 - tintStrength + tintStrength * tint;
	});
	const shadeFactor = shadeColor.map(
		(channel) => 1 - shadeStrength + shadeStrength * channel,
	);
	// Choose an overlay alpha and color whose source-over result matches the
	// multiplied tint/shade at mid-tones, avoiding a full-screen blend mode.
	const gradeOverlay = (factors: number[]) => {
		const alpha = Math.max(0, 1 - Math.min(...factors));
		if (alpha < 0.005) return "rgb(0 0 0 / 0)";
		const channels = factors.map((factor) =>
			Math.round(
				Math.min(1, Math.max(0, 0.5 + (0.5 * (factor - 1)) / alpha)) * 255,
			),
		);
		return `rgb(${channels.join(" ")} / ${alpha.toFixed(3)})`;
	};
	// Rain/snow dimming is softened at night: multiplying an already dark scene by
	// heavy-rain's 0.73 used to crush faces and clothing into grey-blue mud.
	const brightness =
		mix(a.brightness, b.brightness) *
		(1 - (1 - weather.brightness) * (1 - nightness * 0.65));
	const saturation =
		mix(a.saturation, b.saturation) *
		(1 - (1 - weather.saturation) * (1 - nightness * 0.45));
	set("--scene-brightness", brightness.toFixed(3));
	set("--scene-saturation", saturation.toFixed(3));
	set("--nightness", nightness.toFixed(3));
	set("--grade-center", gradeOverlay(tintFactor));
	set(
		"--grade-edge",
		gradeOverlay(tintFactor.map((factor, i) => factor * shadeFactor[i])),
	);
	// The light wash is a normal-blend overlay now. Lifting the sun color toward
	// white keeps the highlights as luminous as the previous screen blend.
	set(
		"--sun-color",
		`rgb(${a.sun.map((channel, i) => Math.round(mix(channel, b.sun[i]) * 0.5 + 127)).join(" ")})`,
	);
	// Moonlight stays diffuse in rain instead of being blocked like direct sun.
	set(
		"--sun-glow",
		Math.min(
			0.65,
			mix(a.glow, b.glow) * (weather.sun * (1 - nightness) + 0.9 * nightness),
		).toFixed(3),
	);
	set("--sun-x", `${mix(a.x, b.x).toFixed(1)}%`);
	set("--sun-y", `${mix(a.y, b.y).toFixed(1)}%`);
	const windowGlow =
		mix(a.windows, b.windows) *
		(preferences.weather === "heavy-rain" ? 0.85 : 1);
	set("--window-glow", windowGlow.toFixed(3));
	// Skip the window-glow layers entirely while the glow is imperceptible.
	scene.classList.toggle("window-glow-off", windowGlow < 0.03);
	set("--weather-color", `rgb(${weather.color.join(" ")})`);
	set("--weather-veil", (weather.veil * (1 - nightness * 0.45)).toFixed(3));
	set(
		"--beam-strength",
		(
			mix(a.glow, b.glow) * (preferences.weather === "sunny" ? 0.75 : 0.08)
		).toFixed(3),
	);
	return { brightness, saturation };
}

type FrameSlot = {
	canvas: HTMLCanvasElement;
	context: CanvasRenderingContext2D;
	frame: number;
	filter: string;
	used: number;
};

type SceneLayer = {
	canvas: HTMLCanvasElement;
	context: CanvasRenderingContext2D;
	sprite: HTMLImageElement;
	duration: number;
	frames: number;
	interval: number;
	lastPaint: number;
	ready: boolean;
	// Last filter string applied to this context, so unchanged grades are free.
	filter: string;
	// Pre-graded frames in a small LRU ring. Filtering the sprite once per
	// frame instead of filtering every crossfade draw keeps steady-state
	// redraws free of ctx.filter while the light stays constant.
	graded: FrameSlot[];
	// A layer whose sprite failed keeps its place by showing the matching
	// crop of the full illustration instead of dropping the whole stack.
	fallback: boolean;
};

type WindowSlot = {
	element: HTMLImageElement | HTMLCanvasElement;
	ready: boolean;
};

const SOURCE_WIDTH = 1920;

function startRainScene(scene: HTMLElement) {
	const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
	const mouse = window.matchMedia("(pointer: fine) and (hover: hover)");
	const layers: SceneLayer[] = [];
	let visible = true;
	let frameRequest = 0;
	let lastTick = 0;
	let windTime = 0;
	let blinkTimer = 0;
	const eyelid = scene.querySelector<HTMLElement>(".rain-blink");
	let preferences = readScenePreferences();

	const base = scene.querySelector<HTMLImageElement>(".rain-base");
	const plate = scene.querySelector<HTMLImageElement>(".rain-plate");
	const windowSlots: WindowSlot[] = Array.from(
		scene.querySelectorAll<HTMLImageElement>(".rain-window"),
	).map((element) => ({ element, ready: false }));
	let plateReady = false;

	// Canvas layers are graded inside their own 2D context. A CSS filter on the
	// canvases (or on their banner-sized parent) would be recomputed over the
	// whole layer stack every time a frame is drawn.
	const grade = {
		brightness: 1,
		saturation: 1,
		fromBrightness: 1,
		fromSaturation: 1,
		targetBrightness: 1,
		targetSaturation: 1,
		start: 0,
		active: false,
	};
	const GRADE_MS = 850;
	// Cubic-bezier(0.25, 0.1, 0.25, 1), the CSS `ease` curve.
	const easeCurve = (x: number) => {
		if (x <= 0) return 0;
		if (x >= 1) return 1;
		const curve = (t: number, p1: number, p2: number) => {
			const inv = 1 - t;
			return 3 * inv * inv * t * p1 + 3 * inv * t * t * p2 + t * t * t;
		};
		let low = 0;
		let high = 1;
		for (let i = 0; i < 12; i++) {
			const mid = (low + high) / 2;
			if (curve(mid, 0.25, 0.25) < x) low = mid;
			else high = mid;
		}
		return curve((low + high) / 2, 0.1, 1);
	};
	function stepGrade(time: number) {
		if (!grade.active) return;
		const progress = Math.min(1, Math.max(0, (time - grade.start) / GRADE_MS));
		const eased = easeCurve(progress);
		grade.brightness =
			grade.fromBrightness +
			(grade.targetBrightness - grade.fromBrightness) * eased;
		grade.saturation =
			grade.fromSaturation +
			(grade.targetSaturation - grade.fromSaturation) * eased;
		if (progress >= 1) {
			grade.brightness = grade.targetBrightness;
			grade.saturation = grade.targetSaturation;
			grade.active = false;
		}
	}
	function setGrade(brightness: number, saturation: number, immediate = false) {
		grade.targetBrightness = brightness;
		grade.targetSaturation = saturation;
		const changed =
			Math.abs(brightness - grade.brightness) > 0.001 ||
			Math.abs(saturation - grade.saturation) > 0.001;
		if (!changed) return;
		if (immediate || motion.matches) {
			grade.brightness = brightness;
			grade.saturation = saturation;
			grade.active = false;
			for (const layer of layers) layer.filter = "";
			return;
		}
		grade.fromBrightness = grade.brightness;
		grade.fromSaturation = grade.saturation;
		grade.start = performance.now();
		grade.active = true;
	}
	function gradeFilter() {
		return `brightness(${grade.brightness.toFixed(3)}) saturate(${grade.saturation.toFixed(3)})`;
	}

	// Damped pointer follows the cursor without restarting a CSS transition
	// on every pointer event. The same values drive the stage and the leaves.
	const pointer = {
		targetX: 0,
		targetY: 0,
		x: 0,
		y: 0,
		active: false,
		raf: 0,
		last: 0,
	};
	function writePointer() {
		scene.style.setProperty("--window-look-x", pointer.x.toFixed(3));
		scene.style.setProperty("--window-look-y", pointer.y.toFixed(3));
	}
	function stepPointer(now: number) {
		pointer.raf = 0;
		const delta = pointer.last ? Math.min(now - pointer.last, 64) : 16;
		pointer.last = now;
		const ease = 1 - Math.exp(-delta / 95);
		pointer.x += (pointer.targetX - pointer.x) * ease;
		pointer.y += (pointer.targetY - pointer.y) * ease;
		const settled =
			Math.abs(pointer.targetX - pointer.x) < 0.002 &&
			Math.abs(pointer.targetY - pointer.y) < 0.002;
		if (settled) {
			pointer.x = pointer.targetX;
			pointer.y = pointer.targetY;
		}
		if (settled && !pointer.active && pointer.x === 0 && pointer.y === 0) {
			pointer.last = 0;
			scene.style.removeProperty("--window-look-x");
			scene.style.removeProperty("--window-look-y");
			return;
		}
		writePointer();
		if (settled) pointer.last = 0;
		else pointer.raf = requestAnimationFrame(stepPointer);
	}
	function wakePointer() {
		if (!pointer.raf) {
			pointer.last = 0;
			pointer.raf = requestAnimationFrame(stepPointer);
		}
	}
	function resetWindows() {
		if (
			!pointer.active &&
			pointer.targetX === 0 &&
			pointer.targetY === 0 &&
			pointer.raf === 0
		)
			return;
		pointer.active = false;
		pointer.targetX = 0;
		pointer.targetY = 0;
		wakePointer();
	}
	window.addEventListener(
		"pointermove",
		(event) => {
			if (
				event.pointerType !== "mouse" ||
				!mouse.matches ||
				motion.matches ||
				!visible
			)
				return;
			const rect = scene.getBoundingClientRect();
			const top = Math.max(0, rect.top);
			const bottom = Math.min(window.innerHeight, rect.bottom);
			if (
				event.clientX < rect.left ||
				event.clientX > rect.right ||
				event.clientY < top ||
				event.clientY > bottom
			) {
				resetWindows();
				return;
			}
			const clamp = (value: number) => Math.max(-1, Math.min(1, value));
			pointer.active = true;
			pointer.targetX = clamp(
				((event.clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1,
			);
			pointer.targetY = clamp(
				((event.clientY - top) / Math.max(1, bottom - top)) * 2 - 1,
			);
			wakePointer();
		},
		{ passive: true },
	);
	document.documentElement.addEventListener("pointerleave", resetWindows);
	window.addEventListener("blur", resetWindows);
	window.addEventListener("scroll", resetWindows, { passive: true });
	mouse.addEventListener("change", resetWindows);

	function refreshLight() {
		const next = updateSceneLight(scene, preferences);
		setGrade(
			next.brightness,
			next.saturation,
			!scene.classList.contains("scene-light-ready"),
		);
	}
	function applyPreferences() {
		scene.dataset.time = preferences.time;
		scene.dataset.weather = preferences.weather;
		refreshLight();
	}
	window.addEventListener(scenePreferenceEvent, (event) => {
		preferences = (event as CustomEvent<Preferences>).detail;
		applyPreferences();
	});
	window.addEventListener("storage", (event) => {
		if (isSceneStorageKey(event.key)) {
			preferences = readScenePreferences();
			applyPreferences();
		}
	});
	applyPreferences();
	requestAnimationFrame(() =>
		requestAnimationFrame(() => scene.classList.add("scene-light-ready")),
	);

	function applyGrade(context: CanvasRenderingContext2D, filter: string) {
		context.filter = filter;
	}
	function drawStaticCrop(
		context: CanvasRenderingContext2D,
		canvas: HTMLCanvasElement,
		graded = true,
	) {
		if (!base?.complete || !base.naturalWidth) return false;
		const x = Number(canvas.dataset.x);
		const y = Number(canvas.dataset.y);
		const width = Number(canvas.dataset.w);
		const height = Number(canvas.dataset.h);
		const scale = base.naturalWidth / SOURCE_WIDTH;
		context.clearRect(0, 0, canvas.width, canvas.height);
		// Window fallbacks keep the CSS filter on `.rain-window`; sprite fallbacks
		// are graded here because their canvases are not CSS-filtered.
		if (graded) applyGrade(context, gradeFilter());
		context.drawImage(
			base,
			x * scale,
			y * scale,
			width * scale,
			height * scale,
			0,
			0,
			canvas.width,
			canvas.height,
		);
		if (graded) applyGrade(context, "none");
		return true;
	}

	let frameUse = 0;
	function gradedFrame(layer: SceneLayer, frame: number, filter: string) {
		const slots = layer.graded;
		for (const slot of slots) {
			if (slot.frame === frame && slot.filter === filter) {
				slot.used = ++frameUse;
				return slot.canvas;
			}
		}
		let victim = slots[0];
		for (const slot of slots) if (slot.used < victim.used) victim = slot;
		const { width, height } = layer.canvas;
		const context = victim.context;
		context.clearRect(0, 0, width, height);
		context.filter = filter;
		context.drawImage(
			layer.sprite,
			(frame % 4) * width,
			Math.floor(frame / 4) * height,
			width,
			height,
			0,
			0,
			width,
			height,
		);
		context.filter = "none";
		victim.frame = frame;
		victim.filter = filter;
		victim.used = ++frameUse;
		return victim.canvas;
	}

	function drawLayer(layer: SceneLayer, time: number) {
		const { canvas, context, sprite, duration, frames } = layer;
		if (layer.fallback) {
			const filter = gradeFilter();
			if (layer.filter === filter) return;
			layer.filter = filter;
			drawStaticCrop(context, canvas);
			return;
		}
		if (!sprite.complete || !sprite.naturalWidth) return;
		const width = canvas.width;
		const height = canvas.height;
		const phase = ((time / duration) * frames) % frames;
		const first = Math.floor(phase);
		const next = (first + 1) % frames;
		const fraction = phase - first;
		const filter = gradeFilter();
		context.clearRect(0, 0, width, height);
		if (!grade.active) {
			// Steady light: reuse each pre-graded frame across all the
			// crossfade steps it participates in.
			if (layer.filter !== "none") {
				layer.filter = "none";
				context.filter = "none";
			}
			const from = gradedFrame(layer, first, filter);
			const to = gradedFrame(layer, next, filter);
			context.globalAlpha = 1 - fraction;
			context.drawImage(from, 0, 0, width, height, 0, 0, width, height);
			context.globalCompositeOperation = "lighter";
			context.globalAlpha = fraction;
			context.drawImage(to, 0, 0, width, height, 0, 0, width, height);
		} else {
			// During a light transition the grade changes every frame, so
			// filter the two draws directly instead of refilling the cache.
			if (layer.filter !== filter) {
				layer.filter = filter;
				applyGrade(context, filter);
			}
			context.globalAlpha = 1 - fraction;
			context.drawImage(
				sprite,
				(first % 4) * width,
				Math.floor(first / 4) * height,
				width,
				height,
				0,
				0,
				width,
				height,
			);
			context.globalCompositeOperation = "lighter";
			context.globalAlpha = fraction;
			context.drawImage(
				sprite,
				(next % 4) * width,
				Math.floor(next / 4) * height,
				width,
				height,
				0,
				0,
				width,
				height,
			);
		}
		context.globalAlpha = 1;
		context.globalCompositeOperation = "source-over";
	}

	// A gust arrives every few seconds: quick rise, slow release. The wind
	// value is smoothed so layers gather speed instead of snapping.
	let wind = 1;
	let gust: { start: number; duration: number; strength: number } | null = null;
	let nextGustAt = 0;

	function paintLayers(time: number) {
		frameRequest = 0;
		if (!visible || motion.matches || document.hidden) return;
		if (!lastTick) {
			// Resuming after a pause: schedule from now so a stored timestamp
			// cannot trigger a burst of gusts on return.
			nextGustAt = time + 900 + Math.random() * 2200;
			gust = null;
		}
		const delta = lastTick ? Math.min(time - lastTick, 50) : 0;
		lastTick = time;
		stepGrade(time);
		if (time >= nextGustAt) {
			gust = {
				start: time,
				duration: 1500 + Math.random() * 1600,
				strength: 0.16 + Math.random() * 0.2,
			};
			nextGustAt = time + gust.duration + 2600 + Math.random() * 5200;
		}
		let target = 1;
		if (gust) {
			const progress = (time - gust.start) / gust.duration;
			if (progress >= 1) {
				gust = null;
			} else {
				const smooth = (value: number) => value * value * (3 - 2 * value);
				const attack = 0.24;
				const envelope =
					progress < attack
						? smooth(progress / attack)
						: 1 - smooth((progress - attack) / (1 - attack));
				target =
					1 + gust.strength * weatherWind[preferences.weather].gust * envelope;
			}
		}
		wind += (target - wind) * (1 - Math.exp(-delta / 140));
		windTime += delta * wind * weatherWind[preferences.weather].speed;
		for (const layer of layers) {
			if (layer.fallback && layer.filter === gradeFilter()) continue;
			if (time - layer.lastPaint < layer.interval) continue;
			drawLayer(layer, windTime);
			layer.lastPaint = time - ((time - layer.lastPaint) % layer.interval);
		}
		frameRequest = requestAnimationFrame(paintLayers);
	}

	function syncLayers() {
		if (frameRequest) cancelAnimationFrame(frameRequest);
		frameRequest = 0;
		lastTick = 0;
		gust = null;
		scene.classList.toggle("scene-offscreen", !visible || document.hidden);
		if (
			visible &&
			!motion.matches &&
			!document.hidden &&
			scene.classList.contains("scene-layers-ready")
		) {
			frameRequest = requestAnimationFrame(paintLayers);
		} else
			for (const layer of layers)
				drawLayer(layer, motion.matches ? 0 : windTime);
	}

	function syncBlink() {
		window.clearTimeout(blinkTimer);
		blinkTimer = 0;
		scene.classList.remove("is-blinking");
		if (!eyelid || !visible || motion.matches || document.hidden) return;
		// One unhurried blink, followed by a long, varying pause.
		blinkTimer = window.setTimeout(
			() => {
				blinkTimer = 0;
				scene.classList.add("is-blinking");
			},
			6500 + Math.random() * 6500,
		);
	}
	if (eyelid)
		eyelid.addEventListener("animationend", (event) => {
			if (event.animationName !== "eye-blink") return;
			syncBlink();
		});

	function enableLayers() {
		if (!plateReady) return;
		if (
			!layers.every((item) => item.ready) ||
			!windowSlots.every((slot) => slot.ready)
		)
			return;
		if (scene.classList.contains("scene-layers-ready")) return;
		scene.classList.add("scene-layers-ready");
		syncLayers();
	}

	function redrawFallbacks() {
		for (const layer of layers) {
			if (layer.fallback) drawLayer(layer, 0);
		}
		for (const slot of windowSlots) {
			if (!(slot.element instanceof HTMLCanvasElement)) continue;
			const context = slot.element.getContext("2d");
			if (context) drawStaticCrop(context, slot.element, false);
		}
	}
	if (base) {
		const onBase = () => {
			redrawFallbacks();
			enableLayers();
		};
		if (base.complete && base.naturalWidth) onBase();
		else base.addEventListener("load", onBase, { once: true });
	}

	if (plate) {
		const markPlate = () => {
			if (plateReady || !plate.complete || !plate.naturalWidth) return;
			plateReady = true;
			enableLayers();
		};
		if (plate.complete) markPlate();
		else plate.addEventListener("load", markPlate, { once: true });
	}

	function prepareWindow(slot: WindowSlot) {
		const leaf = slot.element as HTMLImageElement;
		const markReady = () => {
			if (slot.ready) return;
			slot.ready = true;
			leaf.classList.add("is-ready");
			enableLayers();
		};
		const fallback = () => {
			if (slot.ready) return;
			// Keep the opening filled with the illustration when a leaf fails.
			const canvas = document.createElement("canvas");
			canvas.className = `${leaf.className} rain-window-fallback`;
			canvas.dataset.x = leaf.dataset.x;
			canvas.dataset.y = leaf.dataset.y;
			canvas.dataset.w = String(leaf.width);
			canvas.dataset.h = String(leaf.height);
			canvas.style.cssText = leaf.style.cssText;
			canvas.width = leaf.width;
			canvas.height = leaf.height;
			leaf.replaceWith(canvas);
			slot.element = canvas;
			const context = canvas.getContext("2d");
			if (context) drawStaticCrop(context, canvas, false);
			canvas.classList.add("is-ready");
			slot.ready = true;
			enableLayers();
		};
		if (leaf.complete) {
			if (leaf.naturalWidth > 0) markReady();
			else fallback();
		} else {
			leaf.addEventListener("load", markReady, { once: true });
			leaf.addEventListener("error", fallback, { once: true });
		}
	}
	for (const slot of windowSlots) prepareWindow(slot);

	const sceneCanvases = scene.querySelectorAll<HTMLCanvasElement>(
		".rain-hair, .rain-cloth",
	);
	for (const canvas of sceneCanvases) {
		const context = canvas.getContext("2d");
		const src = canvas.dataset.sprite;
		const duration = Number(canvas.dataset.duration);
		const frames = Number(canvas.dataset.frames);
		if (!context || !src || !duration || !frames) continue;
		const sprite = new Image();
		// 30 FPS keeps the large fabric layer smooth beside the compositor-driven
		// stage translation.
		const interval = 1000 / 30;
		const layer: SceneLayer = {
			canvas,
			context,
			sprite,
			duration,
			frames,
			interval,
			lastPaint: 0,
			ready: false,
			fallback: false,
			filter: "",
			graded: Array.from({ length: 2 }, () => {
				const gradedCanvas = document.createElement("canvas");
				gradedCanvas.width = canvas.width;
				gradedCanvas.height = canvas.height;
				return {
					canvas: gradedCanvas,
					context: gradedCanvas.getContext("2d") as CanvasRenderingContext2D,
					frame: -1,
					filter: "",
					used: 0,
				};
			}),
		};
		sprite.onload = () => {
			layer.ready = true;
			canvas.classList.add("is-ready");
			drawLayer(layer, 0);
			enableLayers();
		};
		sprite.onerror = () => {
			layer.fallback = true;
			layer.ready = true;
			canvas.classList.add("is-ready");
			drawLayer(layer, 0);
			enableLayers();
		};
		layers.push(layer);
		sprite.src = src;
	}

	if ("IntersectionObserver" in window) {
		const observer = new IntersectionObserver(([entry]) => {
			visible = entry.isIntersecting;
			if (!visible) resetWindows();
			scene.classList.toggle("scene-in-view", visible);
			syncLayers();
			syncBlink();
		});
		observer.observe(scene);
	} else {
		visible = true;
		scene.classList.add("scene-in-view");
		syncLayers();
		syncBlink();
	}
	motion.addEventListener("change", () => {
		resetWindows();
		syncLayers();
		syncBlink();
	});
	document.addEventListener("visibilitychange", () => {
		if (document.hidden) resetWindows();
		else refreshLight();
		syncLayers();
		syncBlink();
	});
	window.setInterval(() => {
		if (!document.hidden && preferences.time === "auto") refreshLight();
	}, 60_000);
}

const scene = document.querySelector<HTMLElement>(".hero-scene");
if (scene) startRainScene(scene);
