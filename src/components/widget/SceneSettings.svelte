<script lang="ts">
import { onMount } from "svelte";
import {
	authorScene, readScenePreferences, saveScenePreferences, isSceneStorageKey,
	type ScenePreferences, type SceneTime, type Weather,
} from "@/scripts/scene-preferences";

const timeOptions: { value: SceneTime; label: string }[] = [
	{ value: "auto", label: "自动" }, { value: "day", label: "白天" },
	{ value: "dusk", label: "傍晚" }, { value: "night", label: "晚上" },
];
const weatherOptions: { value: Weather; label: string }[] = [
	{ value: "sunny", label: "天晴" }, { value: "cloudy", label: "阴天" },
	{ value: "light-rain", label: "小雨" }, { value: "heavy-rain", label: "大雨" },
	{ value: "snow", label: "下雪" },
];

let scene: ScenePreferences = { ...authorScene };
$: isAuthorScene = scene.time === authorScene.time && scene.weather === authorScene.weather;

function selectScene(value: ScenePreferences) {
	scene = { ...value };
	saveScenePreferences(scene);
}

onMount(() => {
	scene = readScenePreferences();
	const onStorage = (event: StorageEvent) => {
		if (isSceneStorageKey(event.key)) scene = readScenePreferences();
	};
	window.addEventListener("storage", onStorage);
	return () => window.removeEventListener("storage", onStorage);
});
</script>

<section class="scene-settings" aria-label="主页场景设置">
    <div class="scene-heading">主页场景</div>
    <button type="button" class="author-option" class:selected={isAuthorScene} aria-pressed={isAuthorScene}
            on:click={() => selectScene(authorScene)}>
        作者设计 <small>自动光照 · 小雨</small>
    </button>
    <div class="option-label" id="scene-time-label">时间光照</div>
    <div class="options" role="group" aria-labelledby="scene-time-label">
        {#each timeOptions as option}
            <button type="button" class:selected={scene.time === option.value} aria-pressed={scene.time === option.value}
                    on:click={() => selectScene({ ...scene, time: option.value })}>{option.label}</button>
        {/each}
    </div>
    <div class="option-label" id="scene-weather-label">天气效果</div>
    <div class="options" role="group" aria-labelledby="scene-weather-label">
        {#each weatherOptions as option}
            <button type="button" class:selected={scene.weather === option.value} aria-pressed={scene.weather === option.value}
                    on:click={() => selectScene({ ...scene, weather: option.value })}>{option.label}</button>
        {/each}
    </div>
    <p>自动光照跟随本地时间，选择保存在当前浏览器。</p>
</section>

<style>
    .scene-settings { margin-top: 1rem; padding-top: 0.9rem; border-top: 1px solid var(--surface-border, #8885); }
    .scene-heading { margin-bottom: 0.55rem; font-size: 1.1rem; font-weight: 700; color: var(--deep-text); }
    .option-label { margin: 0.75rem 0 0.35rem; font-size: 0.8rem; font-weight: 600; color: var(--btn-content); }
    .options { display: flex; flex-wrap: wrap; gap: 0.35rem; }
    button {
        border: 1px solid transparent;
        border-radius: 0.55rem;
        padding: 0.4rem 0.6rem;
        background: var(--btn-regular-bg);
        color: var(--btn-content);
        font-size: 0.85rem;
        cursor: pointer;
        transition: background 150ms, border-color 150ms;
    }
    button:hover { background: var(--btn-regular-bg-hover); }
    button:focus-visible { outline: 2px solid var(--primary); outline-offset: 2px; }
    button.selected { border-color: var(--primary); color: var(--primary); }
    .author-option { width: 100%; text-align: left; font-weight: 650; }
    .author-option small { margin-left: 0.3rem; font-size: 0.75rem; font-weight: 400; }
    p { margin: 0.65rem 0 0; color: var(--btn-content); font-size: 0.72rem; line-height: 1.5; }
</style>
