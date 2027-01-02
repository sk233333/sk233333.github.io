export type SceneTime = "auto" | "day" | "dusk" | "night";
export type Weather = "sunny" | "cloudy" | "light-rain" | "heavy-rain" | "snow";
export type ScenePreferences = { time: SceneTime; weather: Weather };

export const authorScene: ScenePreferences = { time: "auto", weather: "light-rain" };
export const scenePreferenceEvent = "blog-scene-preferences-change";
const storageKey = "blog-home-scene-v3";
const times: SceneTime[] = ["auto", "day", "dusk", "night"];
const weathers: Weather[] = ["sunny", "cloudy", "light-rain", "heavy-rain", "snow"];

export function readScenePreferences(): ScenePreferences {
	try {
		const value = JSON.parse(localStorage.getItem(storageKey) || "null");
		return {
			time: times.includes(value?.time) ? value.time : authorScene.time,
			weather: weathers.includes(value?.weather) ? value.weather : authorScene.weather,
		};
	} catch {
		return { ...authorScene };
	}
}

export function saveScenePreferences(value: ScenePreferences) {
	try { localStorage.setItem(storageKey, JSON.stringify(value)); } catch { /* Storage can be disabled. */ }
	window.dispatchEvent(new CustomEvent<ScenePreferences>(scenePreferenceEvent, { detail: value }));
}

export function isSceneStorageKey(key: string | null) {
	return key === storageKey || key === null;
}
