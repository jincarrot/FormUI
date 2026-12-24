# -*- coding: utf-8 -*-
"""展示页共用的样式。尺寸使用游戏界面单位。"""

STYLE = """
.page {
    height: 100%;
    background: rgba(4, 9, 22, .49);
    color: #f4f5ff;
    font-size: 10px;
}
.window {
    position: absolute;
    left: 50%;
    top: 50%;
    width: 436px;
    height: 226px;
    transform: translate(-50%, -50%);
    background: rgba(15, 21, 38, .95);
    border: 1px solid #394256;
    border-radius: 13px;
    box-sizing: border-box;
    backdrop-filter: blur(5px);
    transition: backdrop-filter .22s ease-out;
}
.page.glass { background: rgba(4, 9, 22, .12); }
.glass .window { background: rgba(8, 14, 32, .35); border-color: #c3e0ff77; transition: none; }
.page.clear, .clear .window { background: transparent; }
.toolbar { background: rgba(10, 17, 34, .77); border-radius: 9px; }
.slider { position: absolute; left: 0; top: 101px; width: 153px; height: 24px; }
@media (min-width: 580px) and (min-height: 310px) {
    .window { transform: translate(-50%, -50%) scale(1.20); }
}
@media (min-width: 740px) and (min-height: 400px) {
    .window { transform: translate(-50%, -50%) scale(1.5); }
}
@media (max-width: 455px), (max-height: 242px) {
    .window { transform: translate(-50%, -50%) scale(.82); }
}
@media (max-width: 370px), (max-height: 194px) {
    .window { transform: translate(-50%, -50%) scale(.66); }
}
button {
    display: flex;
    align-items: center;
    justify-content: center;
    color: #b8c4d9;
    background: transparent;
    padding: 0;
    height: 23px;
    border-radius: 5px;
    transition: background-color 180ms, color 180ms, transform 140ms ease-out;
}
button:hover { color: white; background-color: #29354e; }
button:active { transform: scale(.94); }
button.selected { color: #f7fbff; background-color: #33405b; }
button.primary { background-color: #8aefd4; color: #0c3130; font-weight: bold; }
button.primary:hover { background-color: #b1ffe8; color: #102a32; }
button.normal { background-color: #263249; color: #dde6f8; }
button.normal:hover { background-color: #394867; }
.header { position: absolute; top: 8px; left: 12px; width: 412px; height: 26px; }
.brand { position: absolute; top: 4px; left: 26px; font-size: 14px; font-weight: bold; }
.tabs { position: absolute; left: 100px; display: flex; gap: 3px; }
.tabs button { width: 32px; font-size: 10px; }
.tabs .selected { color: #92f2da; background: #1a383f; }
.close { position: absolute; right: 0; width: 23px; }
.stage {
    position: absolute; left: 12px; top: 42px;
    width: 239px; height: 171px;
    background: linear-gradient(180deg, #182949, #111a32);
    border-radius: 9px;
}
.side { position: absolute; left: 267px; top: 44px; width: 153px; height: 167px; }
.title { font-weight: bold; font-size: 16px; }
.muted { color: #94a6c1; font-size: 9px; }
.caption { font-size: 8px; letter-spacing: 1px; font-weight: bold; color: #afc6e5; }
.typePreview { transition: transform .25s ease-out; }
.controls { display: flex; gap: 4px; align-items: center; }
.options { background: #0a1020; padding: 2px; border-radius: 6px; width: 149px; }
.options button { width: 47px; height: 21px; font-size: 9px; }
.actions { position: absolute; bottom: 0; width: 153px; gap: 6px; }
.actions button { height: 26px; }
.actions .primary { width: 94px; }
.actions .normal { width: 53px; }
.enter { animation: appear .36s cubic-bezier(.18,.78,.32,1) both; }
@keyframes appear {
    from { transform: translateY(6px); opacity: .1; }
    to { transform: translateY(0px); opacity: 1; }
}
@keyframes orbit {
    from { transform: rotate(0deg); }
    to { transform: rotate(360deg); }
}
@keyframes glow {
    from { transform: scale(.94); opacity: .55; }
    to { transform: scale(1.1); opacity: 1; }
}
@keyframes rise {
    from { transform: translateY(5px); opacity: .15; }
    to { transform: translateY(0px); opacity: 1; }
}
.motion { animation: orbit 10s linear infinite; }
.halo { animation: glow 2.4s ease-in-out infinite alternate; }
.paused .motion { animation-play-state: paused; }
@keyframes beat {
    0% { transform: scaleY(.23); }
    24% { transform: scaleY(.83); }
    51% { transform: scaleY(.46); }
    72% { transform: scaleY(1); }
    100% { transform: scaleY(.23); }
}
.bar { animation: beat 1s ease-in-out infinite; transform-origin: 50% 100%; }
.reflection { transform-origin: 50% 0%; }
.paused .bar { animation-play-state: paused; }
.station { position: absolute; width: 26px; height: 26px; border-radius: 50%; }
.station:hover { background: #88e8ff33; transform: scale(1.18); }
.ship { transition: transform .65s cubic-bezier(.21,.72,.28,1); pointer-events: none; }
#counter {
    width: 112px; height: 34px; background: #f4f6ff; color: #152544;
    font-size: 14px; font-weight: bold; border-radius: 0;
    transform: rotate(var(--tilt));
    transition: transform .3s cubic-bezier(.2,.9,.3,1.4), background-color .2s;
}
#counter:hover { background: #b1ffe8; }
#counter:active { transform: rotate(var(--tilt)) scale(.88); }
.track { background: #2a364d; height: 6px; width: 153px; overflow: hidden; }
.fill { background: #8aefd4; height: 6px; transition: width .5s ease-out; }
.tiles {
    position: absolute; left: 12px; top: 42px; width: 239px; height: 171px;
    display: grid; grid-template-columns: repeat(3, 1fr);
    grid-template-rows: repeat(2, 1fr); gap: 6px;
}
.tiles.wide { grid-template-columns: repeat(2, 1fr); grid-template-rows: repeat(3, 1fr); }
.tile { background: #1d2a43; border-radius: 7px; animation: rise .38s ease-out both; }
.tile:hover { background: #273957; }
.tile.selected { background: #263e52; border: 1px solid #8aefd4; box-sizing: border-box; }
"""
