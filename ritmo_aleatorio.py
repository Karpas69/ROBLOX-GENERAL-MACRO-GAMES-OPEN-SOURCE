import time
import math
import cv2
import numpy as np
import mss
import pydirectinput
import keyboard

pydirectinput.PAUSE = 0

TEMPLATE_3 = "numero3.png"
TECLA = "3"
CONFIANCA_3 = 0.62
RAIO_GATILHO_PCT = 0.085
COOLDOWN_MESMO_BOTAO = 0.45
COOLDOWN_ENTRE_CLIQUES = 0.05

def mascara_branco_puro(img_bgr):
    b = img_bgr[:, :, 0]
    g = img_bgr[:, :, 1]
    r = img_bgr[:, :, 2]
    return ((b > 220) & (g > 220) & (r > 220)).astype(np.uint8) * 255

tmpl_bgr = cv2.imread(TEMPLATE_3)
if tmpl_bgr is None:
    raise FileNotFoundError(f"Arquivo '{TEMPLATE_3}' não encontrado na pasta!")

tmpl_branco = mascara_branco_puro(tmpl_bgr)
h_orig, w_orig = tmpl_branco.shape
aspecto = w_orig / h_orig

ANGULOS = [i * (math.pi / 4) for i in range(8)]

print("Bot de Ritmo v7 (Multi-Botões + Alta Velocidade) iniciado!")
print("F8 = Ligar/Pausar | F9 = Sair")

ativo = True
ultimo_clique_global = 0
circulos_clicados = []

with mss.mss() as sct:
    monitor = sct.monitors[1]
    largura_tela = monitor["width"]
    altura_tela = monitor["height"]

    raio_gatilho = int(altura_tela * RAIO_GATILHO_PCT)

    templates_meia = []
    for pct_h in (0.055, 0.060, 0.065):
        h_alvo = max(10, int((altura_tela * 0.5) * pct_h))
        w_alvo = max(8, int(h_alvo * aspecto))
        t_redim = cv2.resize(tmpl_branco, (w_alvo, h_alvo), interpolation=cv2.INTER_AREA)
        templates_meia.append((t_redim, w_alvo, h_alvo))

    print(f"Resolução: {largura_tela}x{altura_tela} | Raio de disparo: {raio_gatilho}px")

    while True:
        if keyboard.is_pressed("f9"):
            break

        if keyboard.is_pressed("f8"):
            ativo = not ativo
            circulos_clicados.clear()
            print(f"Bot {'ATIVADO' if ativo else 'PAUSADO'}")
            time.sleep(0.3)

        if ativo:
            img_bgra = np.array(sct.grab(monitor))
            img_bgr = img_bgra[:, :, :3]

            img_meia = cv2.resize(img_bgr, (largura_tela // 2, altura_tela // 2), interpolation=cv2.INTER_NEAREST)
            tela_branca_meia = mascara_branco_puro(img_meia)

            candidatos = []
            for tmpl_esc, w_t, h_t in templates_meia:
                res = cv2.matchTemplate(tela_branca_meia, tmpl_esc, cv2.TM_CCOEFF_NORMED)
                ys, xs = np.where(res >= CONFIANCA_3)
                for y, x in zip(ys, xs):
                    cx = (x + w_t // 2) * 2
                    cy = (y + h_t // 2) * 2
                    candidatos.append((res[y, x], cx, cy))

            candidatos.sort(reverse=True, key=lambda item: item[0])
            botoes_na_tela = []
            for score, cx, cy in candidatos:
                if all(math.hypot(cx - bx, cy - by) > 60 for (bx, by) in botoes_na_tela):
                    botoes_na_tela.append((cx, cy))
                    if len(botoes_na_tela) >= 6:
                        break

            agora = time.time()
            circulos_clicados = [(x, y, t) for (x, y, t) in circulos_clicados if (agora - t) < COOLDOWN_MESMO_BOTAO]

            for cx, cy in botoes_na_tela:
                if any(math.hypot(cx - x, cy - y) < 60 for (x, y, _) in circulos_clicados):
                    continue

                pontos_ciano = 0
                for ang in ANGULOS:
                    px = int(cx + raio_gatilho * math.cos(ang))
                    py = int(cy + raio_gatilho * math.sin(ang))

                    if 3 <= px < largura_tela - 3 and 3 <= py < altura_tela - 3:
                        patch = img_bgr[py - 2:py + 3, px - 2:px + 3]
                        if np.any((patch[:, :, 0] > 190) & (patch[:, :, 1] > 190) & (patch[:, :, 2] < 135)):
                            pontos_ciano += 1

                if pontos_ciano >= 5 and (agora - ultimo_clique_global) > COOLDOWN_ENTRE_CLIQUES:
                    pydirectinput.keyDown(TECLA)
                    time.sleep(0.015)
                    pydirectinput.keyUp(TECLA)

                    ultimo_clique_global = agora
                    circulos_clicados.append((cx, cy, agora))
                    print(f"[ACERTO!] Botão em ({cx}, {cy}) | Lados ciano: {pontos_ciano}/8")
                    break

        time.sleep(0.001)