#!/usr/bin/env python3
"""
Dashboard Web — Monitor de Rede
Comparação em 3 etapas: Repouso / A→B / A↔B
"""

from flask import Flask, render_template_string, jsonify, request
from flask_socketio import SocketIO, emit
import threading
import time
import requests
import subprocess
import platform
from collections import deque

from config import MONITORED_HOSTS, AGENT_PORT, COLLECTION_INTERVAL

app = Flask(__name__)
app.config["SECRET_KEY"] = "network-monitor-secret"
socketio = SocketIO(app, cors_allowed_origins="*")

MAX_POINTS = 120

recent_data = {
    "timestamps": deque(maxlen=MAX_POINTS),
    "metrics": {host: {
        "bandwidth": deque(maxlen=MAX_POINTS),
        "packets": deque(maxlen=MAX_POINTS),
        "latency": deque(maxlen=MAX_POINTS),
        "online": False,
    } for host in MONITORED_HOSTS}
}


def ping_host(target, count=1):
    param = "-n" if platform.system() == "Windows" else "-c"
    try:
        out = subprocess.check_output(
            ["ping", param, str(count), "-W", "2", target],
            stderr=subprocess.STDOUT, universal_newlines=True, timeout=5
        )
        for line in out.split("\n"):
            if "time=" in line.lower():
                for part in line.split():
                    if part.lower().startswith("time=") or part.lower().startswith("tempo="):
                        return float(part.split("=")[1].replace("ms", ""))
        return None
    except Exception:
        return None


def data_collector():
    while True:
        timestamp = time.time() * 1000
        for host in MONITORED_HOSTS:
            try:
                resp = requests.get(f"http://{host}:{AGENT_PORT}/stats", timeout=2)
                if resp.status_code == 200:
                    stats = resp.json()
                    bw = stats.get("bandwidth_bps", 0) / 1e6
                    pk = stats.get("packet_rate", 0)
                    lat = ping_host(host) or 0
                    recent_data["metrics"][host]["bandwidth"].append(bw)
                    recent_data["metrics"][host]["packets"].append(pk)
                    recent_data["metrics"][host]["latency"].append(lat)
                    recent_data["metrics"][host]["online"] = True
                else:
                    _zeros(host)
            except Exception:
                _zeros(host)
                recent_data["metrics"][host]["online"] = False

        socketio.emit("update", {
            "timestamp": timestamp,
            "data": {h: {
                "bandwidth": list(recent_data["metrics"][h]["bandwidth"]),
                "packets": list(recent_data["metrics"][h]["packets"]),
                "latency": list(recent_data["metrics"][h]["latency"]),
                "online": recent_data["metrics"][h]["online"],
            } for h in MONITORED_HOSTS}
        })
        time.sleep(COLLECTION_INTERVAL)


def _zeros(host):
    recent_data["metrics"][host]["bandwidth"].append(0)
    recent_data["metrics"][host]["packets"].append(0)
    recent_data["metrics"][host]["latency"].append(0)


HTML_TEMPLATE = r"""
<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Monitor de Rede</title>
<script src="https://cdn.socket.io/4.5.4/socket.io.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<style>
:root{--bg:#0b0e17;--card:#141824;--border:#1e2536;--text:#e2e8f0;--muted:#64748b;--blue:#38bdf8;--pink:#f472b6;--green:#34d399;--amber:#fbbf24;--red:#f87171;--purple:#a78bfa}
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Segoe UI',system-ui,sans-serif;background:var(--bg);color:var(--text)}
.topbar{background:var(--card);border-bottom:1px solid var(--border);padding:10px 20px;display:flex;align-items:center;justify-content:space-between}
.topbar h1{font-size:16px;font-weight:600}
.topbar .meta{font-size:12px;color:var(--muted);display:flex;gap:12px;align-items:center}
.dot{width:7px;height:7px;border-radius:50%;display:inline-block}
.dot.on{background:var(--green)}.dot.off{background:var(--red)}
.container{max-width:1280px;margin:0 auto;padding:16px}
.hosts{display:flex;gap:10px;margin-bottom:14px}
.hcard{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:10px 14px;flex:1;display:flex;align-items:center;gap:10px}
.hcard .cdot{width:10px;height:10px;border-radius:50%;flex-shrink:0}
.hcard .info{flex:1}
.hcard .ip{font-size:13px;font-weight:600}
.hcard .sub{font-size:11px;color:var(--muted)}
.hcard .val{text-align:right;font-size:18px;font-weight:700;line-height:1.1}
.hcard .val small{font-size:10px;color:var(--muted);font-weight:400;display:block}
.phase-bar{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:14px;margin-bottom:14px}
.phase-bar h2{font-size:13px;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);margin-bottom:10px}
.phase-btns{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.btn{border:none;padding:8px 16px;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer;transition:opacity .15s}
.btn:hover{opacity:.85}
.btn:disabled{opacity:.4;cursor:not-allowed}
.btn-1{background:var(--blue);color:#000}
.btn-2{background:var(--amber);color:#000}
.btn-3{background:var(--pink);color:#000}
.btn-stop{background:var(--red);color:#fff}
.btn-reset{background:var(--border);color:var(--text)}
.phase-status{font-size:12px;color:var(--muted);margin-left:8px}
.phase-status.active{color:var(--green);font-weight:600}
.recording-dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--red);margin-right:4px;animation:blink 1s infinite}
@keyframes blink{0%,100%{opacity:1}50%{opacity:.2}}
.charts{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:14px}
.ccard{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:14px}
.ccard h3{font-size:11px;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);margin-bottom:10px}
.ccard canvas{width:100%!important;height:180px!important}
.results{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:16px;margin-bottom:14px}
.results h2{font-size:14px;font-weight:600;margin-bottom:12px}
table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;padding:8px 10px;color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.3px;border-bottom:1px solid var(--border)}
td{padding:8px 10px;border-bottom:1px solid var(--border)}
tr:last-child td{border-bottom:none}
.phase-label{display:inline-flex;align-items:center;gap:6px}
.phase-dot{width:8px;height:8px;border-radius:50%;display:inline-block}
.val-hl{font-weight:700;font-size:15px}
.full-width{grid-column:1/-1}
.log-box{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:14px;max-height:160px;overflow-y:auto}
.log-box h3{font-size:11px;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);margin-bottom:8px}
.log-entry{font-size:11px;color:var(--muted);padding:2px 0;font-family:monospace}
@media(max-width:768px){.charts{grid-template-columns:1fr}.hosts{flex-direction:column}}
</style>
</head>
<body>
<div class="topbar">
  <h1>Monitor de Rede — Teste Comparativo</h1>
  <div class="meta">
    <span><span class="dot" id="ws-dot"></span> <span id="ws-status">Conectando</span></span>
    <span id="clock"></span>
  </div>
</div>
<div class="container">
  <div class="hosts" id="host-cards"></div>
  <div class="phase-bar">
    <h2>Controle de Etapas</h2>
    <div class="phase-btns">
      <button class="btn btn-1" id="btnP1" onclick="startPhase(1)">Etapa 1 — Repouso</button>
      <button class="btn btn-2" id="btnP2" onclick="startPhase(2)">Etapa 2 — A → B</button>
      <button class="btn btn-3" id="btnP3" onclick="startPhase(3)">Etapa 3 — A ↔ B</button>
      <button class="btn btn-stop" id="btnStop" onclick="stopPhase()" disabled>Parar Gravação</button>
      <button class="btn btn-reset" onclick="resetAll()">Resetar Tudo</button>
      <span class="phase-status" id="phase-status">Nenhuma etapa ativa</span>
    </div>
  </div>
  <div class="charts">
    <div class="ccard"><h3>Throughput por Host (Mbps)</h3><canvas id="ch-bw"></canvas></div>
    <div class="ccard"><h3>Latência por Host (ms)</h3><canvas id="ch-lat"></canvas></div>
    <div class="ccard"><h3>Pacotes/s por Host</h3><canvas id="ch-pk"></canvas></div>
    <div class="ccard"><h3>Throughput Total (Mbps)</h3><canvas id="ch-total"></canvas></div>
  </div>
  <div class="charts">
    <div class="ccard full-width"><h3>Comparação entre Etapas</h3><canvas id="ch-compare" style="height:220px!important"></canvas></div>
  </div>
  <div class="results">
    <h2>Resultados Comparativos</h2>
    <table><thead><tr>
      <th>Etapa</th><th>Duração</th><th>Amostras</th><th>Throughput Médio</th><th>Throughput Pico</th><th>Latência Média</th><th>Latência Pico</th><th>Pacotes/s Médio</th>
    </tr></thead>
    <tbody id="results-body"><tr><td colspan="8" style="text-align:center;color:var(--muted)">Nenhum teste gravado. Inicie uma etapa acima.</td></tr></tbody>
    </table>
  </div>
  <div class="results">
    <h2>Detalhamento por Host</h2>
    <table><thead><tr>
      <th>Etapa</th><th>Host</th><th>Throughput Médio</th><th>Throughput Pico</th><th>Latência Média</th><th>Pacotes/s Médio</th>
    </tr></thead>
    <tbody id="detail-body"><tr><td colspan="6" style="text-align:center;color:var(--muted)">—</td></tr></tbody>
    </table>
  </div>
  <div class="log-box"><h3>Log de Eventos</h3><div id="log"></div></div>
</div>
<script>
var hosts = {{ hosts_json|safe }};
var hostColors = {{ colors_json|safe }};
var MAX = 60;
var currentPhase = 0;
var phaseStartTime = 0;
var phaseNames = {1:"Repouso (sem transferência)",2:"A → B (unidirecional)",3:"A ↔ B (bidirecional)"};
var phaseColors = {1:"#38bdf8",2:"#fbbf24",3:"#f472b6"};
var phaseResults = {1:null,2:null,3:null};
var liveSamples = [];

setInterval(function(){
  document.getElementById("clock").textContent=new Date().toLocaleTimeString("pt-BR");
  if(currentPhase>0){
    var el=((Date.now()-phaseStartTime)/1000).toFixed(0);
    document.getElementById("phase-status").innerHTML='<span class="recording-dot"></span>Etapa '+currentPhase+' gravando... ('+el+'s)';
  }
},1000);

var hcEl=document.getElementById("host-cards");
hosts.forEach(function(h){
  var d=document.createElement("div");d.className="hcard";
  d.id="hc-"+h.replace(/\./g,"_");
  d.innerHTML='<div class="cdot" style="background:'+hostColors[h]+'"></div><div class="info"><div class="ip">'+h+'</div><div class="sub"><span class="dot off"></span> offline</div></div><div class="val">0.00<small>Mbps</small></div>';
  hcEl.appendChild(d);
});

function mkOpts(yl){return{responsive:true,maintainAspectRatio:false,animation:false,interaction:{mode:"index",intersect:false},scales:{x:{display:false},y:{beginAtZero:true,grid:{color:"rgba(255,255,255,0.05)"},ticks:{color:"#64748b",font:{size:10}},title:{display:true,text:yl,color:"#64748b",font:{size:10}}}},plugins:{legend:{labels:{color:"#e2e8f0",font:{size:10},boxWidth:10}}}}}
function mkLine(id,yl,ds){return new Chart(document.getElementById(id).getContext("2d"),{type:"line",data:{labels:[],datasets:ds},options:mkOpts(yl)})}

var chBW=mkLine("ch-bw","Mbps",hosts.map(function(h){return{label:h,data:[],borderColor:hostColors[h],backgroundColor:hostColors[h]+"18",tension:.3,fill:true,borderWidth:1.5,pointRadius:0}}));
var chLat=mkLine("ch-lat","ms",hosts.map(function(h){return{label:h,data:[],borderColor:hostColors[h],backgroundColor:hostColors[h]+"18",tension:.3,fill:true,borderWidth:1.5,pointRadius:0}}));
var chPK=mkLine("ch-pk","pkt/s",hosts.map(function(h){return{label:h,data:[],borderColor:hostColors[h],backgroundColor:hostColors[h]+"18",tension:.3,fill:true,borderWidth:1.5,pointRadius:0}}));
var chTotal=mkLine("ch-total","Mbps",[{label:"Total",data:[],borderColor:"#a78bfa",backgroundColor:"#a78bfa18",tension:.3,fill:true,borderWidth:2,pointRadius:0}]);

var chCompare=new Chart(document.getElementById("ch-compare").getContext("2d"),{
  type:"bar",
  data:{labels:["Throughput Médio (Mbps)","Latência Média (ms)","Pacotes/s Médio"],
    datasets:[
      {label:"Etapa 1 — Repouso",data:[0,0,0],backgroundColor:"#38bdf8"},
      {label:"Etapa 2 — A→B",data:[0,0,0],backgroundColor:"#fbbf24"},
      {label:"Etapa 3 — A↔B",data:[0,0,0],backgroundColor:"#f472b6"}
    ]},
  options:{responsive:true,maintainAspectRatio:false,animation:false,
    scales:{y:{beginAtZero:true,grid:{color:"rgba(255,255,255,0.05)"},ticks:{color:"#64748b"}},
            x:{ticks:{color:"#e2e8f0",font:{size:11}},grid:{display:false}}},
    plugins:{legend:{labels:{color:"#e2e8f0",font:{size:11},boxWidth:12}}}}
});

function pushPt(ch,di,lb,v){if(di===0){ch.data.labels.push(lb);if(ch.data.labels.length>MAX)ch.data.labels.shift()}var ds=ch.data.datasets[di];ds.data.push(v);if(ds.data.length>MAX)ds.data.shift()}
function avg(a){return a.length?a.reduce(function(x,y){return x+y},0)/a.length:0}
function pk(a){return a.length?Math.max.apply(null,a):0}
function addLog(m){var el=document.getElementById("log");var t=new Date().toLocaleTimeString("pt-BR");el.innerHTML='<div class="log-entry">['+t+'] '+m+'</div>'+el.innerHTML}

var socket=io();
socket.on("connect",function(){document.getElementById("ws-dot").className="dot on";document.getElementById("ws-status").textContent="Conectado"});
socket.on("disconnect",function(){document.getElementById("ws-dot").className="dot off";document.getElementById("ws-status").textContent="Desconectado"});

socket.on("update",function(msg){
  var ts=new Date(msg.timestamp).toLocaleTimeString("pt-BR");
  var totalBW=0;var sample={ts:msg.timestamp,hosts:{}};
  hosts.forEach(function(h,i){
    var d=msg.data[h];
    var lbw=d.bandwidth.length?d.bandwidth[d.bandwidth.length-1]:0;
    var llat=d.latency.length?d.latency[d.latency.length-1]:0;
    var lpk=d.packets.length?d.packets[d.packets.length-1]:0;
    totalBW+=lbw;
    sample.hosts[h]={bw:lbw,lat:llat,pk:lpk};
    var card=document.getElementById("hc-"+h.replace(/\./g,"_"));
    if(card){
      card.querySelector(".sub").innerHTML=d.online?'<span class="dot on"></span> online | lat: '+llat.toFixed(1)+'ms':'<span class="dot off"></span> offline';
      card.querySelector(".val").innerHTML=lbw.toFixed(2)+'<small>Mbps</small>';
    }
    pushPt(chBW,i,ts,lbw);pushPt(chLat,i,ts,llat);pushPt(chPK,i,ts,lpk);
  });
  pushPt(chTotal,0,ts,totalBW);
  chBW.update("none");chLat.update("none");chPK.update("none");chTotal.update("none");
  if(currentPhase>0)liveSamples.push(sample);
});

function startPhase(n){
  if(currentPhase>0)stopPhase();
  currentPhase=n;phaseStartTime=Date.now();liveSamples=[];
  document.getElementById("btnP1").disabled=true;
  document.getElementById("btnP2").disabled=true;
  document.getElementById("btnP3").disabled=true;
  document.getElementById("btnStop").disabled=false;
  document.getElementById("phase-status").className="phase-status active";
  addLog("▶ Etapa "+n+" iniciada: "+phaseNames[n]);
}

function stopPhase(){
  if(currentPhase===0)return;
  var n=currentPhase;var dur=(Date.now()-phaseStartTime)/1000;
  var allBW=[],allLat=[],allPK=[];
  var perHost={};hosts.forEach(function(h){perHost[h]={bw:[],lat:[],pk:[]}});
  liveSamples.forEach(function(s){
    var sBW=0;
    hosts.forEach(function(h){
      var d=s.hosts[h];if(d){perHost[h].bw.push(d.bw);perHost[h].lat.push(d.lat);perHost[h].pk.push(d.pk);sBW+=d.bw;allLat.push(d.lat);allPK.push(d.pk)}
    });
    allBW.push(sBW);
  });
  phaseResults[n]={duration:dur,samples:liveSamples.length,avgBW:avg(allBW),peakBW:pk(allBW),avgLat:avg(allLat),peakLat:pk(allLat),avgPK:avg(allPK),perHost:{}};
  hosts.forEach(function(h){phaseResults[n].perHost[h]={avgBW:avg(perHost[h].bw),peakBW:pk(perHost[h].bw),avgLat:avg(perHost[h].lat),avgPK:avg(perHost[h].pk)}});
  addLog("■ Etapa "+n+" parada: "+liveSamples.length+" amostras em "+dur.toFixed(1)+"s");
  currentPhase=0;liveSamples=[];
  document.getElementById("btnP1").disabled=false;
  document.getElementById("btnP2").disabled=false;
  document.getElementById("btnP3").disabled=false;
  document.getElementById("btnStop").disabled=true;
  document.getElementById("phase-status").className="phase-status";
  document.getElementById("phase-status").textContent="Etapa "+n+" gravada";
  updateUI();
}

function resetAll(){
  if(currentPhase>0)stopPhase();
  phaseResults={1:null,2:null,3:null};
  document.getElementById("results-body").innerHTML='<tr><td colspan="8" style="text-align:center;color:var(--muted)">Nenhum teste gravado.</td></tr>';
  document.getElementById("detail-body").innerHTML='<tr><td colspan="6" style="text-align:center;color:var(--muted)">—</td></tr>';
  chCompare.data.datasets[0].data=[0,0,0];chCompare.data.datasets[1].data=[0,0,0];chCompare.data.datasets[2].data=[0,0,0];chCompare.update("none");
  addLog("✕ Dados resetados");
}

function updateUI(){
  var html="";
  [1,2,3].forEach(function(n){
    var r=phaseResults[n];if(!r)return;
    html+='<tr><td><span class="phase-label"><span class="phase-dot" style="background:'+phaseColors[n]+'"></span>Etapa '+n+' — '+phaseNames[n]+'</span></td><td>'+r.duration.toFixed(1)+'s</td><td>'+r.samples+'</td><td class="val-hl">'+r.avgBW.toFixed(3)+' Mbps</td><td>'+r.peakBW.toFixed(3)+' Mbps</td><td class="val-hl">'+r.avgLat.toFixed(2)+' ms</td><td>'+r.peakLat.toFixed(2)+' ms</td><td>'+r.avgPK.toFixed(1)+'</td></tr>';
  });
  if(!html)html='<tr><td colspan="8" style="text-align:center;color:var(--muted)">Nenhum teste gravado.</td></tr>';
  document.getElementById("results-body").innerHTML=html;

  var dh="";
  [1,2,3].forEach(function(n){
    var r=phaseResults[n];if(!r)return;
    hosts.forEach(function(h,hi){
      var p=r.perHost[h];
      dh+='<tr>'+(hi===0?'<td rowspan="'+hosts.length+'"><span class="phase-label"><span class="phase-dot" style="background:'+phaseColors[n]+'"></span>Etapa '+n+'</span></td>':'')+
      '<td><span style="color:'+hostColors[h]+'">'+h+'</span></td><td>'+p.avgBW.toFixed(3)+' Mbps</td><td>'+p.peakBW.toFixed(3)+' Mbps</td><td>'+p.avgLat.toFixed(2)+' ms</td><td>'+p.avgPK.toFixed(1)+'</td></tr>';
    });
  });
  if(!dh)dh='<tr><td colspan="6" style="text-align:center;color:var(--muted)">—</td></tr>';
  document.getElementById("detail-body").innerHTML=dh;

  [1,2,3].forEach(function(n,i){var r=phaseResults[n];chCompare.data.datasets[i].data=r?[r.avgBW,r.avgLat,r.avgPK]:[0,0,0]});
  chCompare.update("none");
}
</script>
</body>
</html>
"""


@app.route("/")
def index():
    import json
    from config import HOST_COLORS
    return render_template_string(
        HTML_TEMPLATE,
        hosts_json=json.dumps(MONITORED_HOSTS),
        colors_json=json.dumps(HOST_COLORS),
    )

@app.route("/api/stats")
def api_stats():
    return jsonify({
        "hosts": MONITORED_HOSTS,
        "data": {h: {
            "bandwidth": list(recent_data["metrics"][h]["bandwidth"]),
            "packets": list(recent_data["metrics"][h]["packets"]),
            "latency": list(recent_data["metrics"][h]["latency"]),
            "online": recent_data["metrics"][h]["online"],
        } for h in MONITORED_HOSTS}
    })

if __name__ == "__main__":
    threading.Thread(target=data_collector, daemon=True).start()
    print("=" * 50)
    print("  Monitor de Rede — Dashboard 3 Etapas")
    print("  http://localhost:5000")
    print("=" * 50)
    print(f"  Hosts: {MONITORED_HOSTS}")
    print(f"  Intervalo: {COLLECTION_INTERVAL}s")
    print()
    socketio.run(app, host="0.0.0.0", port=5000, debug=False, allow_unsafe_werkzeug=True)