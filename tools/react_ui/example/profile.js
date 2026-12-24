'use strict'

const sample = {
    jsx: `import React, { useState } from 'react'

export default function App({ title = '探险手册' }) {
    const [name, setName] = useState('')
    const [count, setCount] = useState(12)

    return (
        <section className="card">
            <div className="title">{title}</div>
            <input
                value={name}
                maxLength={16}
                placeholder="输入你的名字"
                onChange={e => setName(e.target.value)}
            />
            <div className="summary">
                <item itemName="minecraft:diamond"
                      count={count} isEnchanted={count >= 16} />
                <div>{name || '旅行者'} · 钻石 {count} 枚</div>
                <ItemRenderer itemName="minecraft:diamond_pickaxe"
                              isEnchanted durability={72} maxDurability={100} />
            </div>
            <div className="actions">
                <button onClick={() => setCount(n => n + 1)}>
                    收集钻石
                </button>
                <button className="quiet"
                        onClick={() => setCount(0)}>
                    清零
                </button>
                <button className="quiet" onClick={closeUI}>
                    关闭
                </button>
            </div>
        </section>
    )
}`,
    css: `.card {
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    width: 234px;
    padding: 16px;
    background: rgba(12, 25, 42, .87);
    color: #edf7ff;
    border: 1px solid #63838a;
    border-radius: 12px;
    backdrop-filter: blur(6px);
    font-size: 11px;
}
.title {
    font-size: 17px;
    font-weight: bold;
    margin-bottom: 12px;
}
input {
    display: block;
    width: 100%;
    height: 30px;
    padding: 5px 9px;
    background: #f0f8fa;
    color: #183445;
    border: 1px solid #66dfc2;
    border-radius: 6px;
    font-size: 12px;
}
.summary {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin: 12px 0;
    color: #b9cddf;
}
.summary div {
    width: 156px;
    text-align: center;
}
.summary item {
    width: 32px;
    height: 32px;
    font-size: 10px;
}
.actions {
    display: flex;
    gap: 6px;
}
button {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 106px;
    height: 26px;
    color: #0a3633;
    background: #79edce;
    border-radius: 6px;
    transition: transform .15s ease;
}
button.quiet {
    width: 58px;
    color: #eef7ff;
    background: #32455b;
}
button:active {
    transform: scale(.92);
}`
}

if (typeof module === 'object' && module.exports) module.exports = sample
