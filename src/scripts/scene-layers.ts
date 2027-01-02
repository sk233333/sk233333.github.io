// Load the cutouts only when the artwork is visible. The original
// remains visible until the repaired plate has loaded; character layers that
// fail are filled with the matching crop of the original so the rest of the
// stack can still animate.
for (const art of document.querySelectorAll<HTMLElement>("[data-scene-art]")) {
	const scene = art.closest<HTMLElement>(".article-scene, .autumn-scene, .winter-scene") ?? art;
	const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
	let visible = !("IntersectionObserver" in window);
	let started = false;

	function applyCropFallback(image: HTMLImageElement, original: HTMLImageElement | null) {
		if (!original) {
			image.style.display = "none";
			return;
		}
		const wrapper = image.closest<HTMLElement>(".article-wind-layer, .autumn-character-layer, .winter-character-layer") ?? image;
		const stack = wrapper.parentElement;
		if (!stack) {
			image.style.display = "none";
			return;
		}
		const stackWidth = stack.offsetWidth;
		const stackHeight = stack.offsetHeight;
		const width = wrapper.offsetWidth;
		const height = wrapper.offsetHeight;
		if (!stackWidth || !stackHeight || !width || !height) {
			image.style.display = "none";
			return;
		}
		const source = original.currentSrc || original.src;
		if (!source) {
			image.style.display = "none";
			return;
		}
		wrapper.style.backgroundImage = `url("${source}")`;
		wrapper.style.backgroundRepeat = "no-repeat";
		wrapper.style.backgroundSize = `${stackWidth / width * 100}% ${stackHeight / height * 100}%`;
		// A background-position percentage aligns the same point of the image
		// and the box, so the positive box offset yields the negative image shift.
		wrapper.style.backgroundPosition = `${wrapper.offsetLeft / Math.max(1, stackWidth - width) * 100}% ${wrapper.offsetTop / Math.max(1, stackHeight - height) * 100}%`;
		image.style.display = "none";
	}

	function loadImage(image: HTMLImageElement): Promise<boolean> {
		const src = image.dataset.layerSrc;
		if (!src) return Promise.resolve(true);
		return new Promise<boolean>((resolve) => {
			const onLoad = () => {
				image.removeEventListener("error", onError);
				resolve(true);
			};
			const onError = () => {
				image.removeEventListener("load", onLoad);
				resolve(false);
			};
			image.addEventListener("load", onLoad, { once: true });
			image.addEventListener("error", onError, { once: true });
			image.src = src;
		});
	}

	function loadLayers() {
		if (!visible || reduced.matches || started) return;
		started = true;
		const stack = art.querySelector<HTMLElement>("[data-scene-layer-stack]");
		if (!stack) return;
		const original = art.querySelector<HTMLImageElement>(".article-scene-image, .autumn-original, .winter-original");
		const images = [...stack.querySelectorAll<HTMLImageElement>("img[data-layer-src]")];
		const plate = stack.querySelector<HTMLImageElement>(".article-layer-plate, .autumn-plate, .winter-plate");
		const plateTask = plate ? loadImage(plate) : Promise.resolve(false);
		const layerTasks = images
			.filter((image) => image !== plate)
			.map(async (image) => {
				const ok = await loadImage(image);
				if (ok) return true;
				if (image.classList.contains("autumn-atlas-preload")) {
					art.classList.add("atlas-failed");
					return true;
				}
				applyCropFallback(image, original);
				return true;
			});
		Promise.all([plateTask, ...layerTasks]).then(([plateOk]) => {
			if (plateOk) art.classList.add("layers-ready");
		});
	}

	function watchVisibility() {
		if (!("IntersectionObserver" in window)) {
			loadLayers();
			return;
		}
		const loadObserver = new IntersectionObserver(([entry]) => {
			visible = entry.isIntersecting;
			loadLayers();
			if (started) loadObserver.disconnect();
		});
		loadObserver.observe(art);
		// Pause the CSS animations while the artwork is scrolled out of view.
		const pauseObserver = new IntersectionObserver(([entry]) => {
			scene.classList.toggle("scene-paused", !entry.isIntersecting);
		});
		pauseObserver.observe(art);
	}

	reduced.addEventListener("change", loadLayers);
	watchVisibility();
}
