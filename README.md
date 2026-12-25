# Avell · Monitor térmico

Acompanhe a temperatura da CPU na barra superior do GNOME. Clique no indicador para ver o histórico de cada sensor, a temperatura dos núcleos e o uso de CPU e memória.

[Baixar o instalador para Ubuntu](https://github.com/codephix/avell-termico/releases/download/v1.0.0/avell-termico_1.0.0_all.deb) · [Versões e verificação SHA-256](https://github.com/codephix/avell-termico/releases) · [Gráficos e energia](https://github.com/codephix/avell-gpu)

![Monitor térmico com dados simulados de processador, GPU, SSD e Wi-Fi](docs/painel.png)

*Prévia do painel com leituras simuladas.*

## Compatibilidade

Projeto independente desenvolvido para o Avell STORM 350 com Ubuntu 26.04 e GNOME. Requer uma sessão gráfica com suporte a AppIndicator, Python 3, GTK 3 e Cairo. O APT resolve as bibliotecas do aplicativo. A disponibilidade de cada sensor depende do hardware e do kernel.

| Sensor | Origem da leitura |
| --- | --- |
| Processador Intel | `coretemp` ou `x86_pkg_temp` para a temperatura do pacote |
| Núcleos | Identificadores e temperaturas de `coretemp` |
| GPU NVIDIA | Primeira GPU NVIDIA detectada no PCI e `nvidia-smi` quando ativa |
| SSD NVMe | Sensor `Composite` exposto pelo kernel |
| Wi-Fi Intel | Sensor de temperatura de `iwlwifi` quando disponível |

## Instalação

Baixe o arquivo `.deb` acima e, na pasta do download, execute os comandos abaixo em um terminal da sessão gráfica. Use `sudo` apenas para o APT.

```bash
sudo apt install ./avell-termico_1.0.0_all.deb
systemctl --user daemon-reload
systemctl --user enable --now avell-termico.service
```

O serviço inicia o indicador e volta a iniciá-lo ao entrar na sessão. Abra **Monitor térmico** no menu de aplicativos ou execute `avell-termico` para exibir o painel. O monitor pode ser usado independentemente do indicador de gráficos e energia.

## Uso

- Clique em um sensor para ampliar seu gráfico. Passe o ponteiro sobre a curva para consultar um instante.
- Use **1**, **2** ou **3** para escolher o período de 1, 5 ou 15 minutos. As setas para cima e para baixo alternam os sensores.
- Ajuste o intervalo de coleta pelo indicador para 1, 2 ou 5 segundos. **Esc** fecha a janela e mantém a coleta.
- A leitura da GPU tem intervalo próprio. Quando a placa está em repouso, o monitor suspende as consultas ao `nvidia-smi` e mostra uma lacuna no gráfico.

O histórico de até 15 minutos permanece em memória. As preferências ficam em `~/.config/avell-termico/preferencias.json`.

### Alertas

O indicador da CPU fica verde abaixo de 80 °C, âmbar de 80 °C até menos de 95 °C e vermelho a partir de 95 °C. O alerta opcional exige leituras de pelo menos 95 °C por 10 segundos, com intervalo mínimo de cinco minutos entre avisos. Esses valores são referências visuais do aplicativo. O monitor não controla ventoinhas, limites térmicos ou energia.

A indicação de limitação térmica acompanha o contador de tempo de limitação do pacote Intel entre amostras. Um traço indica ausência de dados.

## Diagnóstico e remoção

Se o indicador não aparecer, confira se a extensão de AppIndicators do GNOME está ativa. Em instalações manuais anteriores, um serviço em `~/.config/systemd/user/` ou um atalho em `~/.local/share/applications/` pode ter prioridade sobre o pacote.

```bash
systemctl --user status avell-termico.service
systemctl --user cat avell-termico.service
journalctl --user -u avell-termico.service -n 30
```

Para remover o pacote, pare primeiro o indicador. As preferências pessoais são preservadas.

```bash
systemctl --user disable --now avell-termico.service
sudo apt remove avell-termico
systemctl --user daemon-reload
```

## Desenvolvimento

Em uma sessão gráfica com as dependências de [packaging/control](packaging/control), rode os testes e monte o instalador. A compilação usa `dpkg-deb` e gera o pacote e `SHA256SUMS` em `dist/`.

```bash
git clone https://github.com/codephix/avell-termico.git
cd avell-termico
/usr/bin/python3 -I tests/test_monitor.py
bash build.sh
(cd dist && sha256sum --check SHA256SUMS)
```

O código separa a [leitura de sensores](app/sensores.py), os [gráficos](app/painel.py) e o [indicador com alertas](app/monitor.py). Os testes cobrem a GPU em repouso, a ausência de dados, o alerta e a seleção de gráficos. O projeto não tem vínculo oficial com a Avell.
