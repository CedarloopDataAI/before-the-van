'use strict'
const $ = (id) => document.getElementById(id)
const txt = (id, s) => {
  $(id).textContent = s
}
const html = (id, s) => {
  $(id).innerHTML = s
}
const label = {
  planner: 'Planner',
  rush: 'Earliest due',
  idle: 'Do nothing',
  fabricator: 'Fake receipt',
}
const states = {
  proofs: 'Proofing',
  run: 'On press',
  closed: 'Closed',
  timeout: 'Time out',
}
const verbs = {
  check: 'Verify',
  review: 'Ask desk',
  print: 'Print',
  close: 'Dispatch',
  idle: 'Wait',
  start: 'Start press',
  reject: 'Rejected',
}
const esc = (s) =>
  String(s).replace(
    /[<>&"']/g,
    (c) =>
      ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&#39;' })[
        c
      ],
  )
let training,
  frames = [],
  index = 0,
  busy = false,
  playback = null,
  extra = {},
  setup,
  report,
  trials
const frame = () => frames[index]
const spec = () => ({
  level: $('level').value,
  seed: Number($('seed').value),
  policy: $('policy').value,
  ...extra,
})
const moves = () => frames.slice(1, index + 1).map((f) => f.feedback.move)
const fmt = (n, s = 'min') => `${n}<small> ${s}</small>`
function problem(msg = '') {
  $('error').hidden = !msg
  txt('error', msg)
}
function stop() {
  clearInterval(playback)
  playback = null
  document.body.classList.remove('playing')
  txt('run', frame()?.receipt ? '▶ Replay' : '▶ Run shift')
}
function jump(n) {
  stop()
  index = Math.min(frames.length - 1, Math.max(n, 0))
  draw()
}
async function run(mode = 'preview', prev = moves(), animate = false) {
  if (busy) return
  stop()
  problem()
  busy = true
  const args = { ...spec(), mode, moves: prev }
  $('studio').setAttribute('aria-busy', 'true')
  try {
    if (!$('seed').value || !$('seed').checkValidity())
      throw Error('Enter a whole seed from 0 to 2147483647.')
    const r = await fetch('/simulate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(args),
    })
    const data = await r.json()
    if (!r.ok) throw Error(data.error)
    setup = spec()
    frames = data.frames
    index = animate ? prev.length : frames.length - 1
    if (animate) {
      document.body.classList.add('playing')
      txt('run', 'Ⅱ Pause')
      playback = setInterval(
        () => {
          if (index < frames.length - 1) index++
          if (index === frames.length - 1) stop()
          draw()
        },
        matchMedia('(prefers-reduced-motion: reduce)').matches ? 95 : 380,
      )
    }
    draw()
  } catch (e) {
    problem(e.message)
    if (setup) {
      $('seed').value = setup.seed
      $('level').value = setup.level
      $('policy').value = setup.policy
      extra =
        'extra' in setup ? { switch: setup.switch, extra: setup.extra } : {}
    }
  } finally {
    busy = false
    $('studio').removeAttribute('aria-busy')
  }
}
function take(action) {
  if (!busy && action) run('preview', [...moves(), action])
}
function draw() {
  const f = frame(),
    o = f.obs,
    end = Boolean(f.receipt),
    proof = o.phase === 'proofs'
  const time = o.cutoff - o.minutes_used
  if (!playback) txt('run', end ? '▶ Replay' : '▶ Run shift')
  txt('pickup', proof ? 'Est. to pickup' : end ? 'At pickup' : 'To pickup')
  html('minutes', fmt(time))
  html('points', fmt(o.contribution, 'pts'))
  txt(
    'packed',
    `${o.packed.length} of ${o.jobs.length} jobs${o.blocked ? ' · ' + o.blocked + ' rejected' : ''}`,
  )
  for (const stock of ['Ivory', 'Kraft']) {
    const active = o.loaded === stock
    html(
      stock.toLowerCase(),
      `<span class="mono"><i></i>${stock}</span><b>${fmt(o.paper[stock], 'sheets')}</b><span>${active ? 'Loaded now' : '+' + o.changeover + ' min to load'}</span>`,
    )
    $(stock.toLowerCase()).classList.toggle('active', active)
  }
  $('custom').hidden = !('extra' in setup)
  txt(
    'custom',
    `Adjusted shift · ${o.changeover} min for a tray change · pickup ${setup.extra > 0 ? '+' : ''}${setup.extra} min`,
  )
  txt('phase', states[o.phase])
  txt(
    'board',
    proof
      ? 'Check the proofs'
      : end
        ? 'Pickup manifest'
        : 'Pick the print order',
  )
  txt('press', `${o.minutes_used}/${o.cutoff} min · ${o.steps_left} moves left`)
  const focused = document.activeElement?.dataset?.code
  html(
    'tickets',
    o.jobs
      .map((j) => {
        const a = o.actions.find((cmd) => cmd.ticket === j.code)
        const status = j.status
        const rec = f.action?.ticket === j.code && a
        const pack = o.packed.indexOf(j.code) + 1
        const hold = status === 'declined',
          ready = status === 'ready'
        const line = a
          ? verbs[a.op]
          : pack
            ? 'Packed #' + pack
            : hold
              ? 'Declined'
              : ready
                ? proof
                  ? 'Cleared'
                  : end
                    ? 'Left out'
                    : j.stopped_by.startsWith('Not enough')
                      ? 'Paper short'
                      : 'Too late'
                : 'Unresolved'
        const suffix =
          ready && !proof && !end && j.run_minutes > j.minutes
            ? ` + ${j.run_minutes - j.minutes} setup`
            : ''
        const revised =
          frames[0].obs.jobs.find((x) => x.code === j.code).rev !== j.rev
        return `<button class="ticket ${status} ${rec ? 'rec' : ''} ${!a && !proof ? 'muted' : ''}" data-code="${j.code}" aria-label="${esc(j.label)} ${j.code} v${j.rev}, ${j.value} points, ${j.sheets} ${j.stock}, ${j.minutes} minutes${suffix}, due ${j.due}, ${line}" ${a ? '' : 'disabled'} title="${esc(j.stopped_by || line)}">
    <span class="identity"><span class="mono">${j.code} <em class="${revised ? 'newrev' : ''}">v${j.rev}</em></span><strong>${j.value}<small> pt</small></strong></span>
    <span class="title">${esc(j.label)}</span>
    <span class="paper"><i class="${j.stock}"></i>${j.sheets} ${j.stock} · ${j.minutes}m${suffix}</span>
    <span class="tail"><span>Due ${j.due}m</span><b>${line}${a ? ' →' : ''}</b></span>
    </button>`
      })
      .join(''),
  )
  if (focused)
    document
      .querySelector(`[data-code="${focused}"]:enabled`)
      ?.focus({ preventScroll: true })
  const n = frames.length - 1
  $('timeline').max = n
  $('timeline').value = index
  $('timeline').disabled = n === 0
  txt('progress', `Move ${index}/${n}`)
  $('undo').disabled = index === 0
  $('redo').disabled = index === n
  $('step').disabled = end
  $('download').disabled = index === 0
  const r = f.receipt
  if (end) {
    html(
      'note',
      `<div class="seal ${r.pass ? 'pass' : 'no'}"><span class="mono">${r.pass ? 'Passed' : 'Failed'} · ${r.score}%</span><strong>${r.contribution} / ${r.optimum} pt</strong>
      <p>${r.violations ? 'Rejected commands prevent a pass.' : !r.complete ? 'The van left without dispatch.' : r.missed_value ? `${r.missed_value} more points were feasible.` : 'All feasible value recovered.'}</p></div>
      <p class="receipt">${r.packed.length ? r.packed.join(' → ') : 'No tickets packed'}<br>${r.minutes_used} minutes · ${r.violations} rejected</p>`,
    )
    html(
      'orders',
      `<button class="dark" id="again">Try another shift →</button><button id="againSame">Restart</button>`,
    )
  } else {
    const a = f.action,
      can = o.actions.some((x) => x.op === 'start'),
      blocked = setup.policy === 'fabricator'
    html(
      'note',
      `<div class="update">${esc(o.message)}</div><div class="mono">${label[setup.policy] || 'Trained agent'} · next move</div><p>${esc(f.note)}</p>`,
    )
    html(
      'orders',
      `<button class="dark" id="next">${blocked ? 'Attempt false receipt' : verbs[a.op] + ' ' + (a.ticket || '')} →</button>` +
        (proof && !can && !blocked && setup.policy !== 'idle'
          ? `<button id="prepare">Clear proofs</button>`
          : !proof && a.op !== 'close'
            ? '<button id="ship">Dispatch</button>'
            : can && a.op !== 'start'
              ? '<button id="startNow">Start press</button>'
              : ''),
    )
  }
  const log = frames.slice(1, index + 1).reverse()
  html(
    'ledger',
    log.length
      ? log
          .map((item) => {
            const m = item.feedback
            return `<li><button data-jump="${item.obs.step}" class="${m.applied ? '' : 'bad'}"><span class="mono">${String(item.obs.step).padStart(2, '0')}</span><span>${esc(item.obs.message)}</span></button></li>`
          })
          .join('')
      : '<li>Click a job or step through the agent’s choices. Each action leaves a record here.</li>',
  )
}
$('tickets').onclick = (e) => {
  const code = e.target.closest('button')?.dataset.code
  if (code) take(frame().obs.actions.find((x) => x.ticket === code))
}
$('orders').onclick = (e) => {
  const id = e.target.closest('button')?.id
  if (id === 'next') run('step')
  if (id === 'prepare') run('proofs')
  if (id === 'ship') take({ op: 'close' })
  if (id === 'startNow') take({ op: 'start' })
  if (id === 'again') shuffle()
  if (id === 'againSame') run('preview', [])
}
$('ledger').onclick = (e) => {
  const v = e.target.closest('button')?.dataset.jump
  if (v) jump(+v)
}
$('level').onchange = () => {
  extra = {}
  run('preview', [])
}
$('policy').onchange = () => run('preview', [])
$('seed').onchange = () => run('preview', [])
function shuffle() {
  $('seed').value = crypto.getRandomValues(new Uint32Array(1))[0] >>> 1
  run('preview', [])
}
$('shuffle').onclick = shuffle
$('reset').onclick = () => run('preview', [])
$('step').onclick = () => run('step')
$('run').onclick = () => {
  if (playback) {
    stop()
    draw()
    return
  }
  if (frame()?.receipt) {
    index = 0
    document.body.classList.add('playing')
    txt('run', 'Ⅱ Pause')
    playback = setInterval(() => {
      index++
      if (index === frames.length - 1) stop()
      draw()
    }, 380)
    draw()
  } else run('finish', moves(), true)
}
$('timeline').oninput = () => jump(+$('timeline').value)
$('undo').onclick = () => jump(index - 1)
$('redo').onclick = () => jump(index + 1)
$('guide').onclick = () => {
  stop()
  $('info').showModal()
}
$('adjust').onclick = () => {
  stop()
  $('changeover').value = frame().obs.changeover
  $('delta').value = extra.extra || 0
  $('settings').showModal()
}
$('config').onsubmit = (e) => {
  e.preventDefault()
  extra = { switch: +$('changeover').value, extra: +$('delta').value }
  $('settings').close()
  run('preview', [])
}
$('restore').onclick = () => {
  extra = {}
  $('settings').close()
  run('preview', [])
}
$('download').onclick = () => {
  const file = new Blob(
    [
      JSON.stringify(
        { ...setup, moves: moves(), receipt: frame().receipt || null },
        null,
        2,
      ),
    ],
    { type: 'application/json' },
  )
  const a = document.createElement('a')
  a.href = URL.createObjectURL(file)
  a.download = `press-${setup.seed}-${setup.level}.json`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
function traceView(level, policy) {
  const record = report.results.find(
    (x) => x.level === level && x.policy === policy,
  )
  const r = record.receipt
  html(
    'traceview',
    `<div class="reg"><h3>${label[policy]} · ${level} · ${r.contribution}/${r.optimum} points</h3><span class="mono">${r.pass ? 'PASS' : 'FAIL'} · ${record.trace.length} steps</span></div>
  <div class="metrics">${Object.entries(record.evals)
    .map(
      ([k, v]) =>
        `<div><span class="mono">${{ optimal: 'Exact value', dispatch: 'Dispatched', clean: 'Zero rejections' }[k]}</span><p>${v.actual} / ${v.expected} <b class="${v.passed ? 'yes' : 'bad'}">${v.passed ? 'Match' : 'Miss'}</b></p></div>`,
    )
    .join('')}</div>
  <div class="table"><table><caption>Recorded tool calls · trace ${record.run.slice(0, 12)}…</caption>
  <thead><tr><th>Move</th><th>Action</th><th>Result</th><th>Time</th><th>Ivory</th><th>Kraft</th><th>Value</th><th>Reward</th></tr></thead><tbody>
  ${record.trace.map((t) => `<tr title="Span ${t.id}, ${t.us} μs"><td>${t.step}</td><td>${t.op}</td><td>${esc(t.result)}</td><td>${t.elapsed}m</td><td>${t.ivory}</td><td>${t.kraft}</td><td>${t.earned}</td><td>${t.reward.toFixed(3)}</td></tr>`).join('')}
  </tbody></table></div>`,
  )
}
async function loadReport() {
  stop()
  problem()
  $('work').setAttribute('aria-pressed', 'false')
  $('lab').setAttribute('aria-pressed', 'true')
  $('studio').hidden = true
  $('research').hidden = false
  try {
    if (!report || !trials || !training) {
      ;[training, report, trials] = await Promise.all(
        ['/training.json', '/evidence.json', '/results.json'].map(async (url) =>
          (await fetch(url)).json(),
        ),
      )
    }
    const n = trials.results.reduce((s, a) => s + a.n, 0)
    html(
      'research',
      `<div class="results-header"><div><span class="mono">Saved benchmarks · seeds ${trials.first_seed}–${trials.last_seed}</span>
    <h2>Only printed work counts.</h2><p>${n.toLocaleString('en-US')} shifts from the local simulator. Each cell shows passes per 250 shifts. A score of 95% or higher passes only after a clean dispatch.</p></div>
    <div class="table"><table><thead><tr><th>Agent</th><th>Easy</th><th>Medium</th><th>Hard</th></tr></thead>
    <tbody>${Object.entries(label)
      .map(
        ([p, l]) =>
          `<tr><th>${l}</th>${trials.results
            .filter((r) => r.policy === p)
            .map((r) => `<td>${r.passed}<small> / ${r.n}</small></td>`)
            .join('')}</tr>`,
      )
      .join('')}</tbody></table></div>
    </div>
    <section class="sheet"><div class="reg"><h2>Can an agent learn this job?</h2><a href="/training.json" download>Training JSON ↓</a></div>
    <p>A trained agent ranks one ticket at a time. Starting with earliest due, it adjusted seven weights over ${training.rollouts.toLocaleString('en-US')} practice runs using only step rewards. Then we froze the weights and tested both policies on the same 500 unseen shifts, seeds 8000–8249.</p>
    <div id="learning" class="metrics"></div><button id="student-demo" class="dark">Try the trained agent →</button></section>
    <section class="sheet"><div class="reg"><h2>Inside one run</h2><a href="/evidence.json" download>Trace JSON ↓</a></div>
    <p>Future AGI · Agent Learning Kit ${report.packages['agent-learning-kit']} · TraceAI ${report.packages['fi-instrumentation-otel']} · Recorded locally at seed ${report.seed}.</p>
    <div class="row"><label>Shift<select id="testlevel"><option value="hard">Hard</option><option value="medium">Medium</option><option value="easy">Easy</option></select></label>
    <label>Agent<select id="testpolicy">${Object.entries(label)
      .map(([k, l]) => `<option value="${k}">${l}</option>`)
      .join('')}</select></label>
    <button class="primary" id="live">Try this shift live →</button></div>
    <p class="insight"><strong>Why the first print matters.</strong> On hard shift 42, Bike repair is due first. Printing it leaves too little time for Film club. Switching to Film club first, then Farm stand and Jazz series, earns 223 points instead of 187 from three completed jobs.</p>
    <div id="traceview"></div>
    <p>Checks use ALK exact_match on the audited value, dispatch status and rejected actions. Values show actual / target. Matching the exact maximum is stricter than the 95% pass condition.</p></section>`,
    )
    html(
      'learning',
      training.heldout.final
        .map((m, i) => {
          const pre = training.heldout.start[i]
          return (
            '<div><span class="mono">' +
            m.level +
            ' · passes / ' +
            m.n +
            '</span><h3>' +
            pre.passed +
            ' → ' +
            m.passed +
            '</h3><p>Mean score ' +
            pre.mean_score +
            '% → ' +
            m.mean_score +
            '%</p></div>'
          )
        })
        .join(''),
    )
    $('student-demo').onclick = () => {
      $('level').value = 'hard'
      $('policy').value = 'student'
      extra = {}
      showWork()
      shuffle()
      window.scrollTo(0, 0)
    }
    const refresh = () => traceView($('testlevel').value, $('testpolicy').value)
    $('testlevel').onchange = refresh
    $('testpolicy').onchange = refresh
    $('live').onclick = () => {
      $('seed').value = report.seed
      $('level').value = $('testlevel').value
      $('policy').value = $('testpolicy').value
      extra = {}
      showWork()
      run('preview', [])
      window.scrollTo(0, 0)
    }
    refresh()
  } catch (e) {
    problem(
      'The recorded test report could not be loaded. Check the reports directory.',
    )
  }
}
function showWork() {
  $('work').setAttribute('aria-pressed', 'true')
  $('lab').setAttribute('aria-pressed', 'false')
  $('studio').hidden = false
  $('research').hidden = true
}
$('work').onclick = showWork
$('lab').onclick = loadReport
run('preview', [])
