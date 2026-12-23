import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { CopilotKit, useAgent, useCopilotKit } from '@copilotkit/react-core/v2';
import '@copilotkit/react-core/v2/styles.css';
import { Reader } from './reader/Reader';
import avatar from './assets/avatar.webp';
import './style.css';

function Bubble({ children, outgoing = false }) {
  const [time] = useState(() => new Date().toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' }));
  return <p className={outgoing ? 'bubble user' : 'bubble'}>
    {children}
    <time>{time}{outgoing && <svg width="17" height="12" viewBox="0 0 17 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
      <path d="m1 6 4 4 8-8M8 9l1 1 7-7" />
    </svg>}</time>
  </p>;
}

function Chat({ interactive, headers }) {
  const { agent, isReady } = useAgent({ agentId: 'reader' });
  const { copilotkit } = useCopilotKit();
  const [question, setQuestion] = useState('');
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [selected, setSelected] = useState(null);
  const viewer = agent.messages.find(m => m.role === 'activity' && m.activityType === 'mcp-apps');
  // Keep app actions in the agent's history without speaking for the user in the chat.
  const messages = agent.messages.filter(m =>
    (m.role === 'assistant' || (m.role === 'user' && m.metadata?.source !== 'reader')) &&
    typeof m.content === 'string' && m.content);
  const running = busy || agent.isRunning;
  const history = useRef(null);
  useLayoutEffect(() => {
    const el = history.current;
    el.scrollTop = el.scrollHeight;
    const observer = new ResizeObserver(() => { el.scrollTop = el.scrollHeight; });
    observer.observe(el);
    return () => observer.disconnect();
  }, [viewer?.id, messages.length, messages.at(-1)?.content, running]);

  async function run(text, metadata) {
    if (!isReady || running) return;
    setError(false);
    setBusy(true);
    try {
      if (text) agent.addMessage({ id: crypto.randomUUID(), role: 'user', content: text, metadata });
      await copilotkit.runAgent({ agent });
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  // CopilotKit completes the MCP opener in the runtime. Resume that turn once,
  // after tools/list has finished and the view tool is registered in the host.
  const resumed = useRef(false);
  useEffect(() => {
    if (!interactive || !ready || resumed.current || running) return;
    resumed.current = true;
    if (agent.messages.findLast(m => m.role !== 'activity')?.role === 'tool') void run();
  }, [interactive, ready, running]);

  function send(event) {
    event.preventDefault();
    if (!isReady || running || !question.trim()) return;
    void run(question.trim());
    setQuestion('');
  }

  return <main className="chat">
    <header className="chat-head">
      <div className="identity">
        <img className="logo" src={avatar} alt="" />
        <div><h1>AG2gram</h1><small>{running ? 'печатает…' : !isReady ? 'подключение…' : interactive ? 'GPT-6 Luna' : 'бот'}</small></div>
      </div>
      <button className="reset" onClick={() => location.reload()}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" aria-hidden="true">
          <path d="M4 5v6h6M4 11a8 8 0 1 1 2 7" />
        </svg>Заново
      </button>
    </header>
    <section ref={history} className="history" aria-live="polite">
      <div className="day">Сегодня</div>
      <Bubble>Привет! Я умею открывать Telegram. Даже если ты уже в Telegram.</Bubble>
      {messages.map(m => <Bubble key={m.id} outgoing={m.role === 'user'}>{m.content}</Bubble>)}
      {running && !viewer && <Bubble>Секунду…</Bubble>}
      {error && <p role="alert" className="bubble">Не удалось получить ответ. Попробуй ещё раз.</p>}
    </section>
    {viewer && <Reader viewer={viewer} agent={agent} interactive={interactive} headers={headers}
      onAsk={text => run(text, { source: 'reader' })} onSelected={setSelected} onReady={() => setReady(true)} />}
    {(interactive || !agent.messages.length || error) && <div className="composer"><form onSubmit={send}>
      {selected && <small>№{selected}</small>}
      <input aria-label="Сообщение агенту" placeholder={!agent.messages.length ? 'Открой мне Telegram' : selected ? 'Спросить о посте' : 'Сообщение'} value={question} onChange={event => setQuestion(event.target.value)} />
      <button className="send" disabled={!isReady || running || !question.trim() || (!!viewer && !ready)} aria-label="Отправить">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
          <path d="M3 3.8a1 1 0 0 1 1.4-1L22 11.1a1 1 0 0 1 0 1.8L4.4 21.2A1 1 0 0 1 3 20.1l1.5-6.3L15 12 4.5 10.2Z" />
        </svg>
      </button>
    </form></div>}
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
  if (telegram?.isVersionAtLeast('7.7')) telegram.disableVerticalSwipes();
  if (telegram?.isVersionAtLeast('6.9')) {
    telegram.setHeaderColor('#142433');
    telegram.setBackgroundColor('#101b26');
  }
  const headers = telegram?.initData ? { 'x-telegram-init-data': telegram.initData } : {};
  const root = createRoot(document.getElementById('root'));
  const info = await fetch('/api/mode', { headers });
  if (!info.ok) {
    root.render(<main>Открой Mini App заново из Telegram под аккаунтом владельца.</main>);
    return;
  }
  const { agent: interactive } = await info.json();
  root.render(<CopilotKit runtimeUrl="/api/copilotkit" headers={headers} agent="reader" showDevConsole={false}>
    <Chat interactive={interactive} headers={headers} />
  </CopilotKit>);
}

start();
