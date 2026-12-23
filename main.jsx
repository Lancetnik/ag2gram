import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { CopilotKit, MCPAppsActivityRenderer, useAgent, useCopilotKit } from '@copilotkit/react-core/v2';
import '@copilotkit/react-core/v2/styles.css';
import './style.css';

function Chat() {
  const { agent, isReady } = useAgent({ agentId: 'reader' });
  const { copilotkit } = useCopilotKit();
  const [question, setQuestion] = useState('Открой мне Telegram');
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const viewer = agent.messages.findLast(m => m.role === 'activity' && m.activityType === 'mcp-apps');
  const reply = agent.messages.findLast(m => m.role === 'assistant' && m.content);

  async function send(event) {
    event.preventDefault();
    if (!isReady || busy || !question.trim()) return;
    setBusy(true);
    try {
      agent.addMessage({ id: crypto.randomUUID(), role: 'user', content: question.trim() });
      await copilotkit.runAgent({ agent });
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return <main>
    <header>
      <span className="logo" aria-hidden="true">A²</span>
      <div><h1>AG2gram</h1><small>{isReady ? 'агент в сети' : 'подключение…'}</small></div>
      <button className="reset" onClick={() => location.reload()}>Заново</button>
    </header>
    <section aria-live="polite">
      <p className="bubble">Привет! Я умею открывать Telegram. Даже если ты уже в Telegram.</p>
      {agent.messages.length > 0 && <p className="bubble user">{question}</p>}
      {busy && !viewer && <p className="bubble">Вкладываю один Telegram в другой…</p>}
      {viewer && <div className="frame">
        <MCPAppsActivityRenderer message={viewer} content={viewer.content} activityType={viewer.activityType} agent={agent} />
      </div>}
      {reply && <p className="bubble">{reply.content}</p>}
      {(error || (!busy && agent.messages.length > 0 && !viewer && !reply)) && <p role="alert" className="bubble">Канал не открылся. Нажми «Заново».</p>}
    </section>
    {!agent.messages.length && <form onSubmit={send}>
      <input aria-label="Сообщение агенту" value={question} onChange={event => setQuestion(event.target.value)} />
      <button disabled={!isReady || busy || !question.trim()} aria-label="Отправить">↑</button>
    </form>}
    <footer>AG2 <b>×</b> CopilotKit <b>×</b> MCP Apps</footer>
  </main>;
}

async function start() {
  // Ordinary browser demos need neither the Telegram SDK nor third-party requests.
  if (location.hash.includes('tgWebAppData=')) {
    const sdk = document.createElement('script');
    sdk.src = 'https://telegram.org/js/telegram-web-app.js';
    await new Promise(resolve => {
      sdk.onload = sdk.onerror = resolve;
      document.head.append(sdk);
    });
  }
  const telegram = window.Telegram?.WebApp;
  telegram?.ready();
  telegram?.expand();
  telegram?.disableVerticalSwipes?.();
  const headers = telegram?.initData ? { 'x-telegram-init-data': telegram.initData } : {};
  const root = createRoot(document.getElementById('root'));
  const info = await fetch('/api/copilotkit/info', { headers });
  if (!info.ok) {
    root.render(<main>Открой Mini App заново из Telegram под аккаунтом владельца.</main>);
    return;
  }
  // CopilotKit proxies tools/call, but AG2's bridge checks the advertised
  // capabilities before sending even the first request for posts.
  const mcpApps = { hostCapabilities: { serverTools: {}, openLinks: {} } };
  root.render(<CopilotKit runtimeUrl="/api/copilotkit" headers={headers} agent="reader" mcpApps={mcpApps} showDevConsole={false}>
    <Chat />
  </CopilotKit>);
}

start();
