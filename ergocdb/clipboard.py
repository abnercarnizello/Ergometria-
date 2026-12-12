"""Põe o laudo na área de transferência do Windows, em RTF e em texto, para colar no ErgoPC."""
import ctypes
import os
import sys
import time

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 2


def copiar(rtf, texto):
    if not rtf.startswith('{\\rtf') or not rtf.rstrip().endswith('}'):
        raise ValueError('RTF incompleto.')
    arquivo = os.environ.get('ERGOCDB_CLIPBOARD')  # teste fora do Windows: a área de transferência vira arquivo
    if arquivo:
        with open(arquivo, 'w', encoding='ascii', errors='replace', newline='') as f:
            f.write(rtf)
        return
    if sys.platform != 'win32':
        raise RuntimeError('A área de transferência só é usada no Windows.')
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    # tipos declarados: sem eles, ponteiros e handles são cortados para 32 bits num Python de 64
    k.GlobalAlloc.restype = k.GlobalLock.restype = u.SetClipboardData.restype = ctypes.c_void_p
    k.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    k.GlobalLock.argtypes = k.GlobalUnlock.argtypes = k.GlobalFree.argtypes = [ctypes.c_void_p]
    u.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    u.OpenClipboard.argtypes = u.DestroyWindow.argtypes = [ctypes.c_void_p]
    u.RegisterClipboardFormatW.argtypes = [ctypes.c_wchar_p]
    u.CreateWindowExW.restype = ctypes.c_void_p
    u.CreateWindowExW.argtypes = ([ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint] + [ctypes.c_int] * 4
                                  + [ctypes.c_void_p] * 4)
    formatos = [(u.RegisterClipboardFormatW('Rich Text Format'), rtf.encode('cp1252', 'replace') + b'\0'),
                (CF_UNICODETEXT, texto.replace('\r\n', '\n').replace('\n', '\r\n').encode('utf-16-le') + b'\0\0')]
    # a área de transferência precisa de uma janela dona: aberta sem dona, o SetClipboardData pode falhar
    janela = u.CreateWindowExW(0, 'STATIC', None, 0, 0, 0, 0, 0, None, None, None, None)
    try:
        for _ in range(10):  # outro programa pode estar com ela aberta por um instante
            if u.OpenClipboard(janela):
                break
            time.sleep(0.05)
        else:
            raise RuntimeError('A área de transferência está em uso por outro programa. Tente de novo.')
        try:
            u.EmptyClipboard()
            for formato, dados in formatos:
                h = k.GlobalAlloc(GMEM_MOVEABLE, len(dados))
                ctypes.memmove(k.GlobalLock(h), dados, len(dados))
                k.GlobalUnlock(h)
                if not u.SetClipboardData(formato, h):
                    k.GlobalFree(h)
                    raise RuntimeError('O Windows recusou o laudo na área de transferência.')
        finally:
            u.CloseClipboard()
    finally:
        u.DestroyWindow(janela)
