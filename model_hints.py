"""Bilingual descriptions for the upscaler menu."""
import tkinter as tk
import ui_standard as ui

from methods import (ANIMESHARP, CLEARREALITY, FACEUP_DAT, LANCZOS, MULTIJPG, NOMOS2_HQ, NOMOS8K_DAT,
                     NICKELBACK, SUPERSCALE_SP, SUPERSCALE_8, REALESRGAN_X4,
                     PUREPHOTO, REALESRGAN, REALESRGAN_ANIME, REALWEBPHOTO, REMACRI, SEEDVR2, SEEDVR7, KANDINSKY, SIAX,
                     SWINIR_S, ULTRASHARP, ULTRASHARP_LITE, ULTRASHARP_ORIGINAL, VOSR2)

# Match Scalerina’s wording for models available in both applications.
DESCRIPTIONS = {
    # https://huggingface.co/ai-forever/Real-ESRGAN
    REALESRGAN_X4: (
        'Für fotorealistische Porträts. Das Modell arbeitet Gesichtszüge heraus, die auf kleinen Bildern weich erscheinen.',
        'For photorealistic portraits. Brings out facial features that look soft in small images.'),
    # https://openmodeldb.info/models/4x-NickelbackFS
    NICKELBACK: (
        'Für saubere Fotos mit feinen Details. Soll vorhandene Strukturen beim Vergrößern möglichst bewahren.',
        'For clean photos with fine detail. Aims to preserve existing texture during enlargement.'),
    # https://openmodeldb.info/models/4x-NMKD-Superscale
    SUPERSCALE_SP: (
        'Für Fotos mit sichtbarem Rauschen oder Kompressionsspuren. Glättet diese beim Vergrößern.',
        'For photos with visible noise or compression artifacts. Smooths these during enlargement.'),
    # https://huggingface.co/spaces/imxieyi/waifu2x-ios-model-converter/blob/main/known_models.yaml
    SUPERSCALE_8: (
        'Für klare Fotos mit wenig Rauschen.',
        'For clean photos with little noise.'),
    # https://openmodeldb.info/models/4x-ClearRealityV1
    CLEARREALITY: (
        "Für relativ klare Aufnahmen mit wenig Korn, besonders Gesichter, Haare und Naturmotive. Zeichnet eher weich und natürlich. In unscharfen Hintergründen können Artefakte entstehen.",
        "For fairly clear images with little grain, especially faces, hair and nature scenes. Produces a soft, natural look. Out-of-focus backgrounds may develop artifacts."),
    # https://openmodeldb.info/models/4x-PurePhoto-span
    PUREPHOTO: (
        "Für Amateur- und Profifotos, besonders für Haare und Tierfell. Auch kleine Fotos können gelingen. Als Richtwert nennt der Autor je nach Motiv etwa 300 Pixel an der kürzeren Seite.",
        "For amateur and professional photos, especially hair and fur. Small photos can also work. The author suggests roughly 300 pixels on the shorter side, depending on the subject."),
    # https://openmodeldb.info/models/4x-NomosUni-span-multijpg
    MULTIJPG: (
        "Schneller 4×-Allrounder für JPEG-komprimiertes und bereits skaliertes Bildmaterial.",
        "Fast general-purpose 4× upscaler for JPEG-compressed and previously resized images."),
    # https://openmodeldb.info/models/4x-Nomos2-hq-mosr
    NOMOS2_HQ: (
        "Für saubere Fotos. Bei sichtbaren JPEG-Artefakten empfiehlt der Autor, sie vor dem Vergrößern zu reduzieren.",
        "For clean photos. If JPEG artifacts are visible, the author recommends reducing them before enlargement."),
    # https://openmodeldb.info/models/4x-FaceUpDAT
    FACEUP_DAT: (
        "Für Gesichter auf Fotos mit guter Ausgangsqualität. Auf Porträtaufnahmen trainiert.",
        "For faces in good-quality photos. Trained on portrait images."),
    # https://huggingface.co/ByteDance-Seed/SeedVR2-3B
    SEEDVR2: (
        "Arbeitet Details in weichen Aufnahmen kräftig heraus. Gesichtszüge können sich verändern.",
        "Brings out detail strongly in soft photos. Facial features may change."),
    # https://huggingface.co/ByteDance-Seed/SeedVR2-7B
    SEEDVR7: (
        'Kann feine Strukturen in Haaren, Stoffen und Landschaften ergänzen. Wirkt bei manchen Fotos zurückhaltender als die 3B-Version. Gesichtszüge können sich verändern.',
        'Can add texture to hair, fabrics and landscapes. On some photos the effect is subtler than with the 3B version. Facial features may change.'),
    # https://github.com/kandinskylab/kandinsky-image-sr
    KANDINSKY: (
        'Arbeitet in Porträts feine Hautstrukturen und einzelne Haarsträhnen heraus. Kann die Webstruktur von Kleidung betonen. Kleine Schrift und Gesichtsdetails können sich verändern.',
        'Brings out skin texture and individual strands of hair in portraits. Can emphasize the weave of clothing. Small text and facial details may change.'),
    # https://github.com/cswry/VOSR
    VOSR2: (
        "Ergänzt feine Strukturen auf Oberflächen, die zu glatt wirken.",
        "Adds fine texture to surfaces that look too smooth."),
    # https://openmodeldb.info/models/4x-Nomos8kDAT
    NOMOS8K_DAT: (
        "Für Fotos, die durch Verkleinern oder JPEG-Kompression an Details verloren haben.",
        "For photos that have lost detail through downsampling or JPEG compression."),
    # https://openmodeldb.info/models/4x-RealWebPhoto-v4-dat2
    REALWEBPHOTO: (
        "Für Fotos aus dem Web, besonders nach mehrfachem Skalieren oder erneuter JPEG- oder WebP-Kompression.",
        "For photos from the web, especially after repeated resizing or JPEG or WebP recompression."),
    # https://github.com/xinntao/Real-ESRGAN
    REALESRGAN: (
        "Allrounder für Fotos mit Rauschen, leichten Unschärfen oder Kompressionsspuren.",
        "A general-purpose choice for photos with noise, slight blur or compression artifacts."),
    # https://openmodeldb.info/models/4x-NMKD-Siax-CX
    SIAX: (
        "Allrounder für saubere oder leicht komprimierte Vorlagen. Für JPEG nennt der Autor eine Qualitätseinstellung ab etwa 75.",
        "General-purpose upscaler for clean or lightly compressed inputs. For JPEG, the author suggests a quality setting of about 75 or higher."),
    # https://openmodeldb.info/models/4x-Remacri
    REMACRI: (
        "Betont feine Hautstrukturen bei Porträts und glättet zurückhaltend.",
        "Brings out fine skin texture in portraits with gentle smoothing."),
    # https://openmodeldb.info/models/4x-UltraSharp
    ULTRASHARP_ORIGINAL: (
        "Betont Details und Texturen, auch bei stark JPEG-komprimierten Vorlagen.",
        "Emphasizes detail and texture, including in heavily JPEG-compressed images."),
    # https://openmodeldb.info/models/4x-UltraSharpV2
    ULTRASHARP: (
        "Für realistische Motive, Anime, Cartoons, Illustrationen und Kunstwerke.",
        "For realistic imagery, anime, cartoons, illustrations and artwork."),
    # https://openmodeldb.info/models/4x-UltraSharpV2
    ULTRASHARP_LITE: (
        "Kompaktere Variante für realistische Motive, Anime, Cartoons und Illustrationen.",
        "A compact alternative for realistic subjects, anime, cartoons and illustrations."),
    # https://github.com/JingyunLiang/SwinIR
    SWINIR_S: (
        "Für klare Fotos, die durch bikubisches Verkleinern an Schärfe verloren haben.",
        "For clean photos that have lost sharpness through bicubic downsampling."),
    # https://github.com/xinntao/Real-ESRGAN/blob/master/docs/model_zoo.md
    REALESRGAN_ANIME: (
        "Für Anime-Illustrationen.",
        "For anime illustrations."),
    # https://openmodeldb.info/models/4x-AnimeSharp
    ANIMESHARP: (
        "Für Anime mit markanten Konturen. Auch für Schrift geeignet, besonders in Zeichnungen.",
        "For anime with distinct outlines. Also suitable for lettering, especially in drawings."),
    LANCZOS: (
        "Klassische Skalierung ohne KI. Interpoliert vorhandene Bildpunkte und eignet sich auch für schnelle Größenanpassungen.",
        "Traditional scaling without AI. Interpolates existing pixels and is useful for quick resizing."),
}


def pointer_work_area(widget, x, y):
    if widget.tk.call('tk', 'windowingsystem') == 'win32':
        import ctypes
        from ctypes import wintypes

        class MonitorInfo(ctypes.Structure):
            _fields_ = [('size', wintypes.DWORD), ('monitor', wintypes.RECT),
                        ('work', wintypes.RECT), ('flags', wintypes.DWORD)]

        user32 = ctypes.windll.user32
        nearest = user32.MonitorFromPoint
        nearest.argtypes = (wintypes.POINT, wintypes.DWORD)
        nearest.restype = wintypes.HANDLE
        info = MonitorInfo()
        info.size = ctypes.sizeof(info)
        monitor = nearest(wintypes.POINT(x, y), 2)
        if monitor and user32.GetMonitorInfoW(wintypes.HANDLE(monitor), ctypes.byref(info)):
            return info.work.left, info.work.top, info.work.right, info.work.bottom
    left, top = widget.winfo_vrootx(), widget.winfo_vrooty()
    return left, top, left + widget.winfo_vrootwidth(), top + widget.winfo_vrootheight()


def position_tooltip(window, control):
    """Use Scalerina's cursor offsets and flip each axis independently."""
    window.update_idletasks()
    px, py = control.winfo_pointerxy()
    left, top, right, bottom = pointer_work_area(control, px, py)
    width, height = window.winfo_reqwidth(), window.winfo_reqheight()
    x, y = px + 14, py + 18
    if left <= px < right and x + width > right:
        x = max(left, px - width - 14)
    if top <= py < bottom and y + height > bottom:
        y = max(top, py - height - 18)
    # Tk interprets a leading minus as an offset from the opposite edge.
    window.geometry(f"+{x}+{y}")


class ModelHints:
    """Show a non-focusable hint beside the highlighted row or selected control."""
    def __init__(self, control, selected, language):
        self.control = control
        self.selected = selected
        self.language = language
        self.timer = self.window = self.key = None
        # A closed selector is anchored to the field. An open native menu
        # keeps the hint beside its highlighted row, clear of the pointer.
        self.bridge = None
        self.at_field = False
        for seq in ("<Enter>", "<FocusIn>"):
            control.bind(seq, lambda e: self.schedule(self.selected(), field=True), add="+")
        control.bind("<Leave>", self.leave, add="+")
        for event in ("<ButtonPress>", "<FocusOut>", "<Escape>", "<Unmap>", "<Destroy>"):
            control.bind(event, self.hide, add="+")

    stay = ui.ControlHint.stay
    leave = ui.ControlHint.leave

    def schedule(self, key, *, field=False):
        self.stay()
        if key == self.key and field == self.at_field:
            return
        self.hide()
        if key in DESCRIPTIONS:
            self.key = key
            self.at_field = field
            self.timer = self.control.after(500, self.show)

    def hide(self, *_):
        self.stay()
        ui.forget_hint(self)
        self.key = None
        if self.timer is not None:
            self.control.after_cancel(self.timer)
            self.timer = None
        if self.window is not None:
            self.window.destroy()
            self.window = None

    def show(self):
        self.timer = None
        control = self.control
        window = self.window = tk.Toplevel(control, takefocus=False)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        text = DESCRIPTIONS[self.key][int(self.language() == "en")]
        ui.hint_label(window, text)
        window.bind("<Enter>", self.stay)
        window.bind("<Leave>", self.leave)
        if self.at_field:
            window.update_idletasks()
            if self.window is not window:
                return
            x, y = control.winfo_rootx(), control.winfo_rooty()
            w, h = control.winfo_width(), control.winfo_height()
            area = ui.hint_area(control, x + w // 2, y + h // 2)
            size = window.winfo_reqwidth(), window.winfo_reqheight()
            left, top = ui.hint_origin(area, (x, y, w, h), size, ui.logical_px(control, 6))
            window.geometry(f"+{left}+{top}")
            ui.watch_hint(self)
        else:
            position_tooltip(window, control)
        window.deiconify()

    def bind_menu(self, menu):
        def active(_event):
            index = menu.index("active")
            key = menu.entrycget(index, "value") if index is not None and menu.type(index) == "radiobutton" else None
            self.schedule(key)
        menu.bind("<<MenuSelect>>", active, add="+")
        for event in ("<Unmap>", "<Leave>", "<ButtonRelease-1>", "<Escape>"):
            menu.bind(event, self.hide, add="+")
