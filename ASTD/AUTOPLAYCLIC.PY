import time
import cv2
import numpy as np
import mss
import pydirectinput
import keyboard

pydirectinput.PAUSE = 0

# ================= CONFIGURAÇÕES =================
DELAY_AUTO_BATTLE = 5.0     # Segundos de espera antes de clicar na bolinha vermelha
DELAY_CONFIRM = 5.0         # Segundos de espera antes de clicar no botão verde Confirm

INTERVALO_CHECAGEM = 0.25   # Verifica a tela a cada 0.25s
ESPERA_POS_CLIQUE = 0.60    # Pausa após clicar no Auto Battle
ESPERA_POS_CONFIRM = 1.20   # Pausa após clicar em Confirm

SALVAR_DEBUG = False
# =================================================

def clicar_roblox(x, y):
    """Move o mouse com um micro-ajuste para o Roblox registrar o hover do botão antes do clique."""
    pydirectinput.moveTo(int(x), int(y))
    time.sleep(0.03)
    pydirectinput.moveRel(1, 0)
    time.sleep(0.03)
    pydirectinput.mouseDown(button="left")
    time.sleep(0.05)
    pydirectinput.mouseUp(button="left")

def achar_botao_confirm(img_bgr, w, h):
    """Procura o popup escuro ('Want to spend 20 gems') e retorna o centro do botão verde Confirm."""
    tx1, tx2 = int(w * 0.36), int(w * 0.64)
    ty1, ty2 = int(h * 0.42), int(h * 0.49)
    topo = img_bgr[ty1:ty2, tx1:tx2]

    b_t = topo[:, :, 0].astype(np.int16)
    g_t = topo[:, :, 1].astype(np.int16)
    r_t = topo[:, :, 2].astype(np.int16)

    pct_escuro = np.mean((b_t < 55) & (g_t < 55) & (r_t < 55))
    qtd_roxo = np.sum((b_t > 165) & (r_t > 115) & ((b_t - g_t) > 35))

    if pct_escuro < 0.35 or qtd_roxo < 40:
        return None

    gx1, gx2 = int(w * 0.49), int(w * 0.64)
    gy1, gy2 = int(h * 0.49), int(h * 0.60)
    reg_verde = img_bgr[gy1:gy2, gx1:gx2]

    b_g = reg_verde[:, :, 0].astype(np.int16)
    g_g = reg_verde[:, :, 1].astype(np.int16)
    r_g = reg_verde[:, :, 2].astype(np.int16)

    mascara_verde = ((g_g > 180) & ((g_g - r_g) > 45) & ((g_g - b_g) > 45)).astype(np.uint8) * 255
    contornos, _ = cv2.findContours(mascara_verde, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    melhor_cnt = None
    maior_area = 0
    for cnt in contornos:
        area = cv2.contourArea(cnt)
        if area > maior_area:
            maior_area = area
            melhor_cnt = cnt

    if melhor_cnt is None:
        return None

    cx_r, cy_r, cw, ch = cv2.boundingRect(melhor_cnt)
    if cw >= int(w * 0.04) and ch >= int(h * 0.025):
        return (gx1 + cx_r + cw // 2, gy1 + cy_r + ch // 2)

    return None

def achar_auto_battle_vermelho(img_bgr, w, h):
    """Procura a bolinha vermelha ao lado de 'Auto Battle' no canto inferior esquerdo."""
    rx1, rx2 = int(w * 0.14), int(w * 0.24)
    ry1, ry2 = int(h * 0.74), int(h * 0.86)
    reg = img_bgr[ry1:ry2, rx1:rx2]

    b = reg[:, :, 0].astype(np.int16)
    g = reg[:, :, 1].astype(np.int16)
    r = reg[:, :, 2].astype(np.int16)

    mascara_vermelho = ((r > 165) & ((r - g) > 70) & ((r - b) > 70)).astype(np.uint8) * 255
    contornos, _ = cv2.findContours(mascara_vermelho, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    diam_min = max(12, int(h * 0.020))
    diam_max = int(h * 0.065)

    for cnt in contornos:
        x, y, cw, ch = cv2.boundingRect(cnt)
        if not (diam_min <= cw <= diam_max and diam_min <= ch <= diam_max):
            continue

        proporcao = cw / float(ch)
        preenchimento = cv2.contourArea(cnt) / float(cw * ch)
        if not (0.75 <= proporcao <= 1.35 and preenchimento >= 0.55):
            continue

        cx = rx1 + x + cw // 2
        cy = ry1 + y + ch // 2

        tx1 = max(0, cx - int(cw * 3.5))
        tx2 = max(1, cx - int(cw * 0.7))
        ty1 = max(0, cy - ch // 2)
        ty2 = min(h, cy + ch // 2)
        faixa_texto = img_bgr[ty1:ty2, tx1:tx2]
        pixels_brancos = np.sum(
            (faixa_texto[:, :, 0] > 220) &
            (faixa_texto[:, :, 1] > 220) &
            (faixa_texto[:, :, 2] > 220)
        )

        if pixels_brancos >= 35:
            return (cx, cy)

    return None

print("Bot Auto Battle + Confirmar 20 Gemas (com delay) iniciado!")
print("F8 = Ligar/Pausar | F9 = Sair")

ativo = True
inicio_confirm = None
inicio_vermelho = None

with mss.MSS() as sct:
    mon = sct.monitors[1]
    w_tela = mon["width"]
    h_tela = mon["height"]
    offset_x = mon["left"]
    offset_y = mon["top"]

    print(f"Resolução detectada: {w_tela}x{h_tela}")

    while True:
        if keyboard.is_pressed("f9"):
            break

        if keyboard.is_pressed("f8"):
            ativo = not ativo
            inicio_confirm = None
            inicio_vermelho = None
            print(f"Bot {'ATIVADO' if ativo else 'PAUSADO'}")
            time.sleep(0.3)

        if not ativo:
            time.sleep(0.05)
            continue

        agora = time.time()
        img_bgr = np.asarray(sct.grab(mon))[:, :, :3]

        # 1. Prioridade: tela de gastar 20 gemas (Confirm)
        pos_confirm = achar_botao_confirm(img_bgr, w_tela, h_tela)
        if pos_confirm is not None:
            inicio_vermelho = None
            if inicio_confirm is None:
                inicio_confirm = agora
                print(f"[CONFIRM] Detectado — aguardando {DELAY_CONFIRM:.1f}s para clicar...")

            if (agora - inicio_confirm) >= DELAY_CONFIRM:
                px, py = pos_confirm
                clicar_roblox(offset_x + px, offset_y + py)
                print(f"[CONFIRM] Clicado no botão verde em ({px}, {py})")
                if SALVAR_DEBUG:
                    dbg = img_bgr.copy()
                    cv2.circle(dbg, (px, py), 10, (255, 0, 255), 2)
                    cv2.imwrite("debug_confirm.png", dbg)
                inicio_confirm = None
                time.sleep(ESPERA_POS_CONFIRM)
            else:
                time.sleep(INTERVALO_CHECAGEM)
            continue
        else:
            inicio_confirm = None

        # 2. Bolinha vermelha do Auto Battle
        pos_vermelho = achar_auto_battle_vermelho(img_bgr, w_tela, h_tela)
        if pos_vermelho is not None:
            if inicio_vermelho is None:
                inicio_vermelho = agora
                print(f"[AUTO BATTLE] Vermelho detectado — aguardando {DELAY_AUTO_BATTLE:.1f}s para clicar...")

            if (agora - inicio_vermelho) >= DELAY_AUTO_BATTLE:
                px, py = pos_vermelho
                clicar_roblox(offset_x + px, offset_y + py)
                print(f"[AUTO BATTLE] Clicado em ({px}, {py})")
                if SALVAR_DEBUG:
                    dbg = img_bgr.copy()
                    cv2.circle(dbg, (px, py), 10, (0, 255, 255), 2)
                    cv2.imwrite("debug_autobattle.png", dbg)
                inicio_vermelho = None
                time.sleep(ESPERA_POS_CLIQUE)
            else:
                time.sleep(INTERVALO_CHECAGEM)
            continue
        else:
            inicio_vermelho = None

        time.sleep(INTERVALO_CHECAGEM)