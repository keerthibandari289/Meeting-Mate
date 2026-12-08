import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import test, { after, before } from 'node:test'
import { pathToFileURL } from 'node:url'
import { build } from 'esbuild'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'

function createMemoryStorage() {
  const store = new Map()
  return {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  }
}

let tempDir
let mod

before(async () => {
  globalThis.localStorage = createMemoryStorage()
  globalThis.sessionStorage = createMemoryStorage()

  tempDir = fs.mkdtempSync(path.join('D:/meeting/frontend/tests', '.tmp-assistant-'))
  const outfile = path.join(tempDir, 'assistant_bundle.mjs')

  await build({
    stdin: {
      contents: `
        export { AuthProvider } from './src/context/AuthContext.jsx'
        export { LanguageProvider } from './src/context/LanguageContext.jsx'
        export { NotificationProvider } from './src/context/NotificationContext.jsx'
        export { default as api } from './src/services/api.js'
        export { assistantService } from './src/services/assistantService.js'
        export {
          MeetingAssistant,
          AssistantChatWindow,
          AssistantMessage,
          AssistantInput,
          AssistantSources,
        } from './src/components/assistant/index.js'
        export { AppLayout } from './src/components/layout/AppLayout.jsx'
      `,
      resolveDir: 'D:/meeting/frontend',
      sourcefile: 'entry.js',
      loader: 'js',
    },
    bundle: true,
    platform: 'node',
    format: 'esm',
    jsx: 'automatic',
    define: { 'import.meta.env': '{}' },
    loader: { '.svg': 'dataurl' },
    packages: 'external',
    outfile,
  })

  mod = await import(pathToFileURL(outfile).href)
})

after(() => {
  if (tempDir) {
    fs.rmSync(tempDir, { recursive: true, force: true })
  }
})

function wrapWithProviders(element) {
  const { AuthProvider, LanguageProvider, NotificationProvider } = mod
  return React.createElement(
    MemoryRouter,
    { initialEntries: ['/dashboard'] },
    React.createElement(
      AuthProvider,
      null,
      React.createElement(
        LanguageProvider,
        null,
        React.createElement(NotificationProvider, null, element),
      ),
    ),
  )
}

test('Floating launcher renders inside authenticated AppLayout at bottom-right with glow animation', () => {
  const layoutHtml = renderToStaticMarkup(wrapWithProviders(React.createElement(mod.AppLayout)))

  assert.match(layoutHtml, /id="meeting-assistant-toggle"/)
  assert.match(layoutHtml, /aria-expanded="false"/)
  assert.match(layoutHtml, /aria-label="Open Meeting Mate AI Assistant"/)
  assert.match(layoutHtml, /animate-ping/)
  assert.match(layoutHtml, /fixed bottom-5 end-4/)
})

test('AssistantChatWindow renders header, controls, welcome message, loading state, error alert & responsive panel', () => {
  const welcomeHtml = renderToStaticMarkup(
    wrapWithProviders(
      React.createElement(mod.AssistantChatWindow, {
        messages: [
          {
            id: 'welcome',
            role: 'assistant',
            content:
              "Hello! I'm your Meeting Mate AI Assistant. Ask me anything about your previous meetings!",
            sources: [],
          },
        ],
        inputValue: '',
        onInputChange: () => {},
        onSendMessage: () => {},
        onClearConversation: () => {},
        onMinimize: () => {},
        onClose: () => {},
        isLoading: false,
        errorMessage: '',
      }),
    ),
  )

  assert.match(welcomeHtml, /Meeting Mate AI Assistant/)
  assert.match(welcomeHtml, /Online/)
  assert.match(welcomeHtml, /aria-label="Clear conversation"/)
  assert.match(welcomeHtml, /aria-label="Minimize assistant"/)
  assert.match(welcomeHtml, /aria-label="Close assistant"/)
  assert.match(
    welcomeHtml,
    /Hello! I&#x27;m your Meeting Mate AI Assistant\. Ask me anything about your previous meetings!/,
  )
  assert.match(welcomeHtml, /id="assistant-chat-input"/)
  assert.match(welcomeHtml, /placeholder="Ask about your meetings\.\.\."/)
  assert.match(welcomeHtml, /aria-label="Send message"/)
  assert.match(welcomeHtml, /w-\[calc\(100vw-1\.5rem\)\].*sm:w-\[400px\] md:w-\[420px\]/)

  const loadingAndErrorHtml = renderToStaticMarkup(
    wrapWithProviders(
      React.createElement(mod.AssistantChatWindow, {
        messages: [
          { id: 'u1', role: 'user', content: 'Show pending tasks' },
          {
            id: 'a1',
            role: 'assistant',
            content: 'The team agreed to finish the dashboard.',
            sources: [
              {
                meeting_id: 42,
                meeting_title: 'Project Planning Meeting',
                meeting_date: '2026-12-08',
                source_type: 'summary',
                excerpt: 'Complete the dashboard before next review.',
              },
            ],
          },
        ],
        inputValue: 'Next question',
        onInputChange: () => {},
        onSendMessage: () => {},
        onClearConversation: () => {},
        onMinimize: () => {},
        onClose: () => {},
        isLoading: true,
        errorMessage: 'Upstream Groq timeout occurred.',
      }),
    ),
  )

  assert.match(loadingAndErrorHtml, /Show pending tasks/)
  assert.match(loadingAndErrorHtml, /The team agreed to finish the dashboard\./)
  assert.match(loadingAndErrorHtml, /Searching your meetings and generating answer\.\.\./)
  assert.match(loadingAndErrorHtml, /role="alert"/)
  assert.match(loadingAndErrorHtml, /Upstream Groq timeout occurred\./)
  assert.match(loadingAndErrorHtml, /href="\/meetings\/42"/)
  assert.match(loadingAndErrorHtml, /Project Planning Meeting/)
  assert.match(loadingAndErrorHtml, /Meeting summary/)
  assert.match(loadingAndErrorHtml, /Complete the dashboard before next review\./)
})

test('MeetingAssistant interactive state handlers wire open, minimize, close, clear, and source navigation cleanly', () => {
  const source = fs.readFileSync(
    'D:/meeting/frontend/src/components/assistant/MeetingAssistant.jsx',
    'utf8',
  )
  assert.match(source, /const handleToggleOpen = useCallback\(\(\) => \{\s*setIsOpen\(\(prev\) => !prev\)/)
  assert.match(source, /const handleMinimize = useCallback\(\(\) => \{\s*setIsOpen\(false\)/)
  assert.match(source, /const handleClose = useCallback\(\(\) => \{\s*setIsOpen\(false\)/)
  assert.match(source, /assistantService\.sendMessage/)
  assert.match(source, /assistantService\.clearConversation/)
  assert.match(source, /const handleSourceClick = useCallback\(\(\) => \{\s*setIsOpen\(false\)/)
})

test('assistantService sends grounded chat payloads and clears conversation via backend API', async () => {
  const { api, assistantService } = mod
  const calls = []
  const originalAdapter = api.defaults.adapter
  api.defaults.adapter = async (config) => {
    calls.push({
      method: config.method?.toUpperCase(),
      url: config.url,
      data: config.data ? JSON.parse(config.data) : null,
    })
    return {
      data: {
        answer: 'Confirmed decision reached.',
        conversation_id: 'conv-abc',
        sources: [{ meeting_id: 12, meeting_title: 'Budget Sync', source_type: 'decision' }],
        model: 'openai/gpt-oss-120b',
        language: 'te',
      },
      status: 200,
      statusText: 'OK',
      headers: {},
      config,
    }
  }

  try {
    const res = await assistantService.sendMessage({
      message: 'What did we decide on budget?',
      conversation_id: null,
      language: 'te',
    })
    assert.equal(res.conversation_id, 'conv-abc')
    assert.equal(res.sources[0].meeting_id, 12)

    await assistantService.clearConversation('conv-abc')
    assert.deepEqual(calls[0], {
      method: 'POST',
      url: '/assistant/chat',
      data: {
        message: 'What did we decide on budget?',
        conversation_id: null,
        language: 'te',
      },
    })
    assert.deepEqual(calls[1], {
      method: 'DELETE',
      url: '/assistant/conversations/conv-abc',
      data: null,
    })
  } finally {
    api.defaults.adapter = originalAdapter
  }
})
