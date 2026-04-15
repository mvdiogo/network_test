#!/usr/bin/env python3
"""
Configuração do sistema de monitoramento de rede
"""

# Hosts a serem monitorados (IPs dos PCs na rede)
MONITORED_HOSTS = [
    "192.168.20.171",   # PC1
    "192.168.20.103",   # PC2
]

# Porta do agente de monitoramento
AGENT_PORT = 9100

# Intervalo de coleta em segundos
COLLECTION_INTERVAL = 2

# Cores para cada host no dashboard
HOST_COLORS = {
    "192.168.20.171": "#4cc9f0",   # PC1 - azul
    "192.168.20.103": "#f72585",   # PC2 - rosa
}

# IP do servidor (onde roda o dashboard)
SERVER_IP = "192.168.20.174"