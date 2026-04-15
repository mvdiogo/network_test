# Monitor de Rede — Comparação 1 vs 2 Usuários

## Arquitetura

```
  PC1 (192.168.20.171)          PC2 (192.168.20.103)
  ┌────────────────┐            ┌────────────────┐
  │  agent.py      │            │  agent.py      │
  │  porta 9100    │            │  porta 9100    │
  └───────┬────────┘            └───────┬────────┘
          │                             │
          └──────────┬──────────────────┘
                     │
          ┌──────────▼──────────┐
          │  Servidor           │
          │  192.168.20.174     │
          │  servidor.py        │
          │  porta 5000         │
          │  (Dashboard Web)    │
          └─────────────────────┘
```

## Instalação

### Em TODOS os computadores (servidor + PCs):

```bash
pip3 install psutil
```

### No servidor (192.168.20.174):

```bash
pip3 install flask flask-socketio requests
```

### Copie os arquivos:

- **Servidor**: `config.py`, `servidor.py`
- **PC1 e PC2**: `config.py`, `agent.py`

## Como usar

### 1. Inicie o agente em cada PC:

```bash
# No PC1 (192.168.20.171):
python3 agent.py

# No PC2 (192.168.20.103):
python3 agent.py
```

Se a interface de rede não for detectada automaticamente:
```bash
python3 agent.py --interface eth0
```

### 2. Inicie o servidor/dashboard:

```bash
# No servidor (192.168.20.174):
python3 servidor.py
```

### 3. Abra o dashboard:

Acesse `http://192.168.20.174:5000` em qualquer navegador da rede.

### 4. Execute os testes de comparação:

**Método manual:**

1. Clique em **"Iniciar Teste: 1 Usuário"**
2. Gere tráfego apenas do PC1 (ping, download, etc.)
3. Clique em **"Parar Teste"**
4. Clique em **"Iniciar Teste: 2 Usuários"**
5. Gere tráfego de PC1 e PC2 simultaneamente
6. Clique em **"Parar Teste"**
7. Veja o painel de comparação

**Método automatizado:**
```bash
bash teste.sh
```

**Método manual:**
1. Crie um arquivo usando 
```bash
dd if=/dev/zero of=arq1gb.dat bs=1M count=1024
```

2. Copie o arquivo para o outro computador
```bash
scp arq1gb.dat mvdiogo@192.168.20.103:/home/mvdiogo/Downloadsls -la
```

## Verificação rápida

Teste se os agentes estão funcionando:
```bash
curl http://192.168.20.171:9100/health
curl http://192.168.20.103:9100/health
curl http://192.168.20.171:9100/stats
```

## Problemas comuns

| Problema | Solução |
|----------|---------|
| "Aguardando dados" | Verifique se os agentes estão rodando nos PCs |
| Agente não detecta interface | Use `--interface nome_da_interface` |
| Firewall bloqueando | Libere a porta 9100 nos PCs e 5000 no servidor |
| Bandwidth sempre zero | Espere 2-3 coletas (o agente precisa de 2 leituras para calcular a taxa) |
