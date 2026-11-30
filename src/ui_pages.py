from __future__ import annotations

from portfolio_ui import render_page


def render_device_auth_page() -> str:
    body = """
  <section class="metrics">
    <div class="metric accent"><div class="metric-label">OAuth grant</div><div class="metric-value">RFC 8628</div><div class="metric-note">Device authorization flow</div></div>
    <div class="metric good"><div class="metric-label">Credential store</div><div class="metric-value">0600</div><div class="metric-note">User-scoped local permissions</div></div>
    <div class="metric"><div class="metric-label">Registered tools</div><div class="metric-value" id="tools-count">—</div><div class="metric-note">MCP server registry</div></div>
    <div class="metric warn"><div class="metric-label">Browser</div><div class="metric-value">Safari</div><div class="metric-note">macOS verification target</div></div>
  </section>

  <main class="workspace" style="grid-template-columns:390px minmax(0,1fr)">
    <section class="panel">
      <div class="panel-header"><h2 class="panel-title">Device activation</h2><span class="panel-tag">OAuth 2.0</span></div>
      <div class="panel-body stack">
        <div class="pipeline-step"><span class="step-index">1</span><span>Generate a short-lived device and user code.</span></div>
        <div class="pipeline-step"><span class="step-index">2</span><span>Open Safari and approve the activation code.</span></div>
        <div class="pipeline-step"><span class="step-index">3</span><span>Poll the token endpoint until authorization completes.</span></div>
        <div class="pipeline-step"><span class="step-index">4</span><span>Use scoped credentials to invoke MCP tools.</span></div>
        <div class="actions" style="display:grid"><button class="btn" id="start-btn">Start device flow</button><a class="btn ghost" id="verify-link" href="/device" target="_blank">Open Safari verification</a><button class="btn secondary" id="poll-btn">Poll token endpoint</button></div>
        <div class="field"><label>Issued user code</label><div class="answer" id="user-code" style="font-size:30px;text-align:center;font-weight:900;letter-spacing:.12em;font-family:ui-monospace,monospace">—</div></div>
      </div>
    </section>

    <section class="panel output">
      <div class="panel-header"><h2 class="panel-title">MCP operations console</h2><span class="panel-tag" id="auth-state">No session started</span></div>
      <div class="panel-body stack">
        <div class="result-banner" id="mcp-banner"><strong>Awaiting device flow</strong><span>Generate a device code or inspect the MCP tool registry.</span></div>
        <div class="actions"><button class="btn secondary" id="tools-btn">List MCP tools</button><button class="btn ghost" id="diagnostics-btn">Run repo diagnostics</button></div>
        <div class="empty-state" id="empty-state"><div><div class="empty-icon">⌁</div><strong>No operation output yet</strong><p>OAuth responses, token state, scope details, MCP tool schemas, and diagnostics will render here.</p></div></div>
        <div id="output" class="hidden"></div>
      </div>
    </section>
  </main>
"""
    script = r"""
let deviceCode = '';
function setBanner(kind,title,note){const el=$('mcp-banner');el.className='result-banner '+kind;el.innerHTML=`<strong>${esc(title)}</strong><span>${esc(note)}</span>`}
function show(title,data){$('empty-state').classList.add('hidden');$('output').classList.remove('hidden');$('output').innerHTML=`<div class="item-card"><div class="item-head"><span class="item-title">${esc(title)}</span></div><pre>${esc(typeof data === 'string' ? data : pretty(data))}</pre></div>`}
async function startFlow(){
  const btn=$('start-btn');setBusy(btn,true,'Starting…');setBanner('', 'Requesting device code', 'POST /oauth/device/code');
  try{
    const body=new URLSearchParams({client_id:'kushagra-ai-cli',scope:'read:projects run:agents eval:write',account_name:'Kushagra Gupta'});
    const data=await requestJSON('/oauth/device/code',{method:'POST',body});
    deviceCode=data.device_code;$('user-code').textContent=data.user_code;$('verify-link').href=data.verification_uri_complete;$('auth-state').textContent='Awaiting Safari approval';
    setBanner('warn','Device code issued','Open Safari verification, approve the code, then poll for a token.');
    show('RFC 8628 device authorization response',data);
  }catch(e){setBanner('bad','Device flow failed',e.message);show('Error',e.message)}finally{setBusy(btn,false,'Start device flow')}
}
async function pollToken(){
  const btn=$('poll-btn');setBusy(btn,true,'Polling…');
  if(!deviceCode){setBanner('warn','No device code yet','Start the device flow first.');setBusy(btn,false,'Poll token endpoint');return}
  try{
    const body=new URLSearchParams({grant_type:'urn:ietf:params:oauth:grant-type:device_code',device_code:deviceCode,client_id:'kushagra-ai-cli'});
    const data=await requestJSON('/oauth/token',{method:'POST',body});$('auth-state').textContent='Authorized';setBanner('good','Device authorized',`Scopes: ${data.scope}`);show('OAuth token response',data);
  }catch(e){setBanner('warn','Authorization still pending or failed',e.message);show('Token endpoint response',e.message)}finally{setBusy(btn,false,'Poll token endpoint')}
}
async function listTools(){
  const btn=$('tools-btn');setBusy(btn,true,'Loading…');
  try{const data=await requestJSON('/mcp/tools');$('tools-count').textContent=(data.tools||[]).length;setBanner('good','MCP registry loaded',`${(data.tools||[]).length} scoped tools available`);show('Registered MCP tools',data)}catch(e){setBanner('bad','Tool registry failed',e.message);show('Error',e.message)}finally{setBusy(btn,false,'List MCP tools')}
}
async function diagnostics(){
  const btn=$('diagnostics-btn');setBusy(btn,true,'Running…');
  try{const data=await requestJSON('/mcp/call',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({tool_name:'run_repo_diagnostics',arguments:{}})});setBanner('good','Diagnostics complete','Scoped MCP call succeeded.');show('Repository diagnostics',data)}catch(e){setBanner('bad','Scoped diagnostics failed',e.message);show('Error',e.message)}finally{setBusy(btn,false,'Run repo diagnostics')}
}
$('start-btn').addEventListener('click',startFlow);$('poll-btn').addEventListener('click',pollToken);$('tools-btn').addEventListener('click',listTools);$('diagnostics-btn').addEventListener('click',diagnostics);listTools();
"""
    return render_page(
        title="MCP Safari Device Agent",
        eyebrow="AI platform security · Project 06",
        description="A Model Context Protocol operations console secured by OAuth 2.0 Device Authorization, macOS Safari verification, scoped credentials, and auditable tool execution for terminal AI workflows.",
        body=body,
        script=script,
        steps=[
            "Generate an RFC 8628 device code and verify it in Safari.",
            "Store scoped credentials outside the repository with restrictive permissions.",
            "Enforce token scopes before every MCP tool invocation.",
        ],
        accent="#818cf8",
        accent_2="#38bdf8",
        theme="mcp",
    )
