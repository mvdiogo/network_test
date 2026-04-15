#!/bin/bash
# ============================================================
#  teste.sh — Teste comparativo em 3 etapas
#  Executar NO SERVIDOR (192.168.20.174)
#
#  NÃO usa SSH. Você abre terminais nos PCs e roda os
#  comandos que o script indicar.
#
#  Pré-requisito: iperf3 instalado nos 2 PCs
#    sudo apt install iperf3
# ============================================================

PC_A="192.168.20.171"
PC_B="192.168.20.103"
AGENT_PORT=9100
DURACAO=20   # segundos por etapa

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

echo ""
echo -e "${BOLD}═══════════════════════════════════════════════════${NC}"
echo -e "${BOLD}   TESTE COMPARATIVO DE REDE — 3 ETAPAS${NC}"
echo -e "   $(date '+%d/%m/%Y %H:%M:%S')"
echo -e "${BOLD}═══════════════════════════════════════════════════${NC}"
echo -e "   PC_A : ${CYAN}$PC_A${NC}"
echo -e "   PC_B : ${CYAN}$PC_B${NC}"
echo -e "   Duração por etapa: ${YELLOW}${DURACAO}s${NC}"
echo ""

# ── Verificação dos agentes ──────────────────────────────────
echo -e "${BOLD}[Verificação]${NC} Testando agentes..."
OK=1
for host in $PC_A $PC_B; do
    RESP=$(curl -s --connect-timeout 3 "http://$host:$AGENT_PORT/health" 2>/dev/null)
    if [ $? -eq 0 ] && echo "$RESP" | grep -q '"ok"'; then
        HNAME=$(echo "$RESP" | grep -o '"hostname":"[^"]*"' | cut -d'"' -f4)
        echo -e "  ${GREEN}✓${NC} $host ($HNAME) — agente online"
    else
        echo -e "  ${RED}✗${NC} $host — agente OFFLINE"
        echo -e "    → No PC, execute: ${CYAN}python3 agent.py${NC}"
        OK=0
    fi
done
if [ "$OK" -eq 0 ]; then echo -e "\n${RED}Corrija os problemas acima e tente novamente.${NC}"; exit 1; fi

# Teste de latência base
LAT=$(ping -c 1 -W 2 $PC_A 2>/dev/null | grep 'time=' | sed 's/.*time=\([0-9.]*\).*/\1/')
echo -e "  Latência servidor→PC_A: ${YELLOW}${LAT:-?}ms${NC}"
LAT=$(ping -c 1 -W 2 $PC_B 2>/dev/null | grep 'time=' | sed 's/.*time=\([0-9.]*\).*/\1/')
echo -e "  Latência servidor→PC_B: ${YELLOW}${LAT:-?}ms${NC}"
echo ""

# ── Contagem regressiva ─────────────────────────────────────
countdown() {
    local secs=$1
    local label=$2
    for i in $(seq $secs -1 1); do
        printf "\r  ${YELLOW}[%s]${NC} %02d segundos restantes..." "$label" "$i"
        sleep 1
    done
    printf "\r  ${GREEN}[%s]${NC} Concluído!                    \n" "$label"
}

# ── Coleta de stats durante a fase ───────────────────────────
collect_stats() {
    local label=$1 secs=$2
    echo "" > /tmp/net_stats_$label.log
    for i in $(seq 1 $((secs / 2))); do
        for host in $PC_A $PC_B; do
            STATS=$(curl -s --connect-timeout 2 "http://$host:$AGENT_PORT/stats" 2>/dev/null)
            if [ -n "$STATS" ]; then
                BW=$(echo "$STATS" | grep -o '"bandwidth_bps":[0-9.]*' | cut -d: -f2)
                PK=$(echo "$STATS" | grep -o '"packet_rate":[0-9.]*' | cut -d: -f2)
                echo "$host bw=$BW pk=$PK" >> /tmp/net_stats_$label.log
            fi
        done
        sleep 2
    done
}

print_stats() {
    local label=$1
    local file="/tmp/net_stats_$label.log"
    if [ ! -s "$file" ]; then echo "  Sem dados coletados."; return; fi

    for host in $PC_A $PC_B; do
        local bw_vals=$(grep "$host" "$file" | grep -o 'bw=[0-9.]*' | cut -d= -f2)
        if [ -n "$bw_vals" ]; then
            local avg_bw=$(echo "$bw_vals" | awk '{s+=$1;n++}END{if(n>0)printf "%.3f",s/n/1000000; else print "0"}')
            local max_bw=$(echo "$bw_vals" | sort -n | tail -1 | awk '{printf "%.3f",$1/1000000}')
            local avg_pk=$(grep "$host" "$file" | grep -o 'pk=[0-9.]*' | cut -d= -f2 | awk '{s+=$1;n++}END{if(n>0)printf "%.1f",s/n; else print "0"}')
            echo -e "    ${CYAN}$host${NC}  throughput: ${BOLD}${avg_bw}${NC} Mbps (pico: ${max_bw} Mbps)  |  pacotes/s: ${avg_pk}"
        fi
    done
}


# ══════════════════════════════════════════════════════════════
echo -e "${BOLD}═══════════════════════════════════════════════════${NC}"
echo -e "${CYAN}  ETAPA 1 — REPOUSO (sem transferência)${NC}"
echo -e "${BOLD}═══════════════════════════════════════════════════${NC}"
echo ""
echo -e "  Nenhuma ação necessária nos PCs."
echo -e "  → No dashboard, clique: ${BOLD}[Etapa 1 — Repouso]${NC}"
read -p "  Pressione ENTER para iniciar a medição..."
echo ""

collect_stats "etapa1" $DURACAO &
CPID=$!
countdown $DURACAO "Etapa 1"
wait $CPID 2>/dev/null

echo ""
echo -e "  ${BOLD}Resultados Etapa 1:${NC}"
print_stats "etapa1"
echo ""
echo -e "  → No dashboard, clique: ${BOLD}[Parar Gravação]${NC}"
read -p "  Pressione ENTER para continuar..."
echo ""


# ══════════════════════════════════════════════════════════════
echo -e "${BOLD}═══════════════════════════════════════════════════${NC}"
echo -e "${YELLOW}  ETAPA 2 — TRANSFERÊNCIA A → B (unidirecional)${NC}"
echo -e "${BOLD}═══════════════════════════════════════════════════${NC}"
echo ""
echo -e "  ${BOLD}Abra um terminal no PC_B ($PC_B) e execute:${NC}"
echo ""
echo -e "    ${GREEN}iperf3 -s${NC}"
echo ""
echo -e "  ${BOLD}Abra um terminal no PC_A ($PC_A) e PREPARE (não execute ainda):${NC}"
echo ""
echo -e "    ${GREEN}iperf3 -c $PC_B -t $DURACAO -i 2${NC}"
echo ""
echo -e "  → No dashboard, clique: ${BOLD}[Etapa 2 — A → B]${NC}"
read -p "  Quando tudo pronto, ENTER aqui e EXECUTE o iperf3 no PC_A..."
echo ""

collect_stats "etapa2" $DURACAO &
CPID=$!
countdown $DURACAO "Etapa 2"
wait $CPID 2>/dev/null

echo ""
echo -e "  ${BOLD}Resultados Etapa 2:${NC}"
print_stats "etapa2"
echo ""
echo -e "  → No PC_B, encerre o iperf3 servidor (Ctrl+C)"
echo -e "  → No dashboard, clique: ${BOLD}[Parar Gravação]${NC}"
read -p "  Pressione ENTER para continuar..."
echo ""


# ══════════════════════════════════════════════════════════════
echo -e "${BOLD}═══════════════════════════════════════════════════${NC}"
echo -e "${RED}  ETAPA 3 — TRANSFERÊNCIA A ↔ B (bidirecional)${NC}"
echo -e "${BOLD}═══════════════════════════════════════════════════${NC}"
echo ""
echo -e "  ${BOLD}No PC_A ($PC_A), execute:${NC}"
echo ""
echo -e "    ${GREEN}iperf3 -s -p 5201${NC}"
echo ""
echo -e "  ${BOLD}No PC_B ($PC_B), execute:${NC}"
echo ""
echo -e "    ${GREEN}iperf3 -s -p 5202${NC}"
echo ""
echo -e "  ${BOLD}PREPARE os clientes (não execute ainda):${NC}"
echo ""
echo -e "  No PC_A:  ${GREEN}iperf3 -c $PC_B -p 5202 -t $DURACAO -i 2${NC}"
echo -e "  No PC_B:  ${GREEN}iperf3 -c $PC_A -p 5201 -t $DURACAO -i 2${NC}"
echo ""
echo -e "  → No dashboard, clique: ${BOLD}[Etapa 3 — A ↔ B]${NC}"
read -p "  Quando tudo pronto, ENTER aqui e EXECUTE os 2 clientes ao mesmo tempo..."
echo ""

collect_stats "etapa3" $DURACAO &
CPID=$!
countdown $DURACAO "Etapa 3"
wait $CPID 2>/dev/null

echo ""
echo -e "  ${BOLD}Resultados Etapa 3:${NC}"
print_stats "etapa3"
echo ""
echo -e "  → Encerre os servidores iperf3 nos PCs (Ctrl+C)"
echo -e "  → No dashboard, clique: ${BOLD}[Parar Gravação]${NC}"
read -p "  Pressione ENTER para finalizar..."
echo ""


# ══════════════════════════════════════════════════════════════
echo -e "${BOLD}═══════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  TESTE CONCLUÍDO${NC}"
echo -e "  $(date '+%d/%m/%Y %H:%M:%S')"
echo -e "${BOLD}═══════════════════════════════════════════════════${NC}"
echo ""
echo -e "  ${BOLD}RESUMO NO TERMINAL:${NC}"
echo ""
echo -e "  ┌─────────────────────────────────────────────────┐"
echo -e "  │  Etapa 1 — Repouso (baseline)                  │"
print_stats "etapa1"
echo -e "  ├─────────────────────────────────────────────────┤"
echo -e "  │  Etapa 2 — A → B (unidirecional)               │"
print_stats "etapa2"
echo -e "  ├─────────────────────────────────────────────────┤"
echo -e "  │  Etapa 3 — A ↔ B (bidirecional)                │"
print_stats "etapa3"
echo -e "  └─────────────────────────────────────────────────┘"
echo ""
echo -e "  Dashboard completo: ${CYAN}http://192.168.20.174:5000${NC}"
echo ""

# Limpeza
rm -f /tmp/net_stats_etapa*.log