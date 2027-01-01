"""Before/after canvas with a shared viewport and movable divider."""
import math
import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk
from looks import apply_look

from language import translate
from theme import APP_BG, MUTED, PREVIEW_BG, TEXT

HANDLE_SIZE = 44
HANDLE_RADIUS = 17


def draw_divider(image, x, scale=1.0):
    """Render the three preview columns at their fitted export scale."""
    draw = ImageDraw.Draw(image, 'RGBA')
    for start, end, color, opacity in (
        (x - scale, x + 2 * scale, 0, 95),
        (x, x + scale, 255, 235),
    ):
        for column in range(max(0, math.floor(start)), min(image.width, math.ceil(end))):
            coverage = min(column + 1, end) - max(column, start)
            draw.line((column, 0, column, image.height - 1),
                      fill=(color, color, color, round(opacity * coverage)))


def label_comparison(image, split):
    size = max(10, round(min(image.size) / 24))
    font = ImageFont.load_default(size=size)
    draw = ImageDraw.Draw(image, 'RGBA')
    margin = max(2, round(size * 0.65))
    pad_x, pad_y = max(2, size // 3), max(1, size // 5)
    for left, right, label, align_left in (
        (0, split, translate('Vorher'), True),
        (split, image.width, translate('Nachher'), False),
    ):
        x0, y0, x1, y1 = font.getbbox(label)
        width, height = x1 - x0 + 2 * pad_x, y1 - y0 + 2 * pad_y
        if width + 2 * margin > right - left or height + 2 * margin > image.height:
            continue
        x = left + margin if align_left else right - margin - width
        y = image.height - margin - height
        draw.rounded_rectangle((x, y, x + width - 1, y + height - 1),
                               radius=pad_y, fill=(18, 18, 18, 170))
        draw.text((x + pad_x - x0, y + pad_y - y0), label, font=font, fill='white')


def compose_comparison(before, after, fraction, look=None, *, preview_size=None):
    """Render the full frame at the result resolution using the canvas split."""
    width, height = after.size
    split = max(0, min(width, round(fraction * width)))
    output = Image.new('RGB', after.size)
    if split:
        source_box = (0, 0, split * before.width / width, before.height)
        with before.resize((split, height), Image.Resampling.LANCZOS, box=source_box) as left:
            output.paste(left, (0, 0))
    if split < width:
        with after.crop((split, 0, width, height)) as right:
            if look is None:
                output.paste(right, (split, 0))
            else:
                with apply_look(right, look) as graded:
                    output.paste(graded, (split, 0))
    if 0 < split < width:
        # The saved image always shows the whole frame, including when the canvas is zoomed.
        scale = max(width / preview_size[0], height / preview_size[1]) if preview_size else 1.0
        draw_divider(output, split, scale)
    label_comparison(output, split)
    return output


def slider_handle():
    """Draw a small neutral grip at higher resolution for smooth edges."""
    scale = 4
    size = HANDLE_SIZE * scale
    middle = size // 2
    radius = HANDLE_RADIUS * scale
    shadow = Image.new('RGBA', (size, size))
    ImageDraw.Draw(shadow).ellipse(
        (middle - radius, middle - radius + scale, middle + radius, middle + radius + scale),
        fill=(0, 0, 0, 115),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(2 * scale))
    face = Image.new('RGBA', (size, size))
    draw = ImageDraw.Draw(face)
    draw.ellipse((middle - radius, middle - radius, middle + radius, middle + radius),
                 fill='#fafafa', outline='#d7d7d7', width=scale)
    for direction in (-1, 1):
        points = [(middle + direction * x * scale, middle + y * scale) for x, y in ((4, -4), (8, 0), (4, 4))]
        draw.line(points, fill='#292929', width=2 * scale, joint='curve')
    return Image.alpha_composite(shadow, face).resize((HANDLE_SIZE, HANDLE_SIZE), Image.Resampling.LANCZOS)


def handle_position(divider, left, top, right, bottom):
    inset = min(HANDLE_SIZE // 2, (right - left) // 2)
    return max(left + inset, min(right - inset, divider)), (top + bottom) // 2


class Comparison(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, bg=PREVIEW_BG, highlightthickness=0, takefocus=True)
        self.before_image = self.after_image = self.rendered = None
        self.handle = ImageTk.PhotoImage(slider_handle(), master=self)
        self.look_basis = self.look = None
        self.detail_state = None
        self.fraction = 0.5
        self.zoom = 1.0
        self.pixel_size = False
        self.pan = (0.0, 0.0)
        self.view_key = None
        self.drag = None
        self.pressed_handle = False
        self.pending = False
        self.layer_key = self.last_split = self.notice_key = None
        self.layers = ()
        self.fit_notice_job = None
        self.bind('<Configure>', self.schedule)
        self.bind('<Button-1>', self.press_divider)
        self.bind('<B1-Motion>', self.divide)
        self.bind('<Motion>', self.hover)
        self.bind('<Leave>', lambda event: self.configure(cursor=''))
        # Tk 8.6 on Aqua assigns button 3 to the physical middle button.
        middle = 3 if '<ButtonRelease-3>' in self.event_info('<<PasteSelection>>') else 2
        self.bind(f'<ButtonPress-{middle}>', self.pan_start)
        self.bind(f'<B{middle}-Motion>', self.pan_move)
        self.bind('<MouseWheel>', self.wheel)
        self.bind('<Button-4>', self.wheel)
        self.bind('<Button-5>', self.wheel)
        self.bind('<Double-Button-1>', self.double_click)

    def show(self, before=None, after=None, *, reset_divider=False, view_key=None):
        keep_view = view_key is not None and view_key == self.view_key and not reset_divider
        if keep_view:
            left, top, width, height = self.geometry()
        self.view_key = view_key
        self.detail_state = None
        self.look_basis = self.look = None
        # Decoded previews are shared with the navigation cache.
        self.before_image, self.after_image = before, after
        self.layer_key = None
        if reset_divider:
            self.fraction = 0.5
        self.configure(cursor='')
        self.drag = None
        if not keep_view:
            self.fit(notice_ms=0)
            return
        canvas_width, canvas_height = self.winfo_width(), self.winfo_height()
        _, _, new_width, new_height = self.geometry()
        self.pan = (
            (left - (canvas_width - width) / 2) * new_width / width,
            (top - (canvas_height - height) / 2) * new_height / height,
        )
        self.cancel_fit_notice()
        self.schedule()

    def preview_look(self, basis, look):
        if basis is not self.look_basis or look != self.look:
            self.look_basis, self.look = basis, look
            self.layer_key = None
            self.schedule()

    def hold_detail(self):
        self.detail_state = self.zoom, self.pixel_size, self.pan
        self.full_size()

    def release_detail(self):
        if self.detail_state is not None:
            self.zoom, self.pixel_size, self.pan = self.detail_state
            self.detail_state = None
            self.schedule()

    def fit(self, event=None, *, notice_ms=2000):
        self.pixel_size = False
        self.zoom, self.pan = 1.0, (0.0, 0.0)
        self.cancel_fit_notice()
        if notice_ms and self.before_image is not None:
            self.fit_notice_job = self.after(notice_ms, self.hide_fit_notice)
        self.schedule()

    def leave_zoom(self, event):
        if self.before_image is not None and (self.pixel_size or self.zoom != 1.0):
            self.fit()
            return 'break'

    def full_size(self):
        if self.before_image is None:
            return
        self.cancel_fit_notice()
        self.pixel_size = True
        self.pan = (0.0, 0.0)
        self.schedule()

    def hide_fit_notice(self):
        self.fit_notice_job = None
        self.delete('zoom_notice')
        self.notice_key = None

    def cancel_fit_notice(self):
        if self.fit_notice_job is not None:
            self.after_cancel(self.fit_notice_job)
            self.hide_fit_notice()

    def schedule(self, event=None):
        if not self.pending:
            self.pending = True
            self.after_idle(self.draw)

    def fit_scale(self, image):
        return min(self.winfo_width() / image.width, self.winfo_height() / image.height)

    def display_scale(self, image):
        return 1.0 if self.pixel_size else self.fit_scale(image) * self.zoom

    def geometry(self):
        image = self.after_image or self.before_image
        cw, ch = self.winfo_width(), self.winfo_height()
        scale = self.display_scale(image)
        width, height = max(1, round(image.width * scale)), max(1, round(image.height * scale))
        bound_x = max(0, (width - cw) / 2)
        bound_y = max(0, (height - ch) / 2)
        px = max(-bound_x, min(bound_x, self.pan[0]))
        py = max(-bound_y, min(bound_y, self.pan[1]))
        return round((cw - width) / 2 + px), round((ch - height) / 2 + py), width, height

    def over_handle(self, event):
        center = self.coords('divider_handle')
        return bool(center) and math.hypot(event.x - center[0], event.y - center[1]) <= HANDLE_RADIUS

    def press_divider(self, event):
        self.focus_set()
        # A first click elsewhere can move the handle under the pointer.
        self.pressed_handle = self.over_handle(event)
        if not self.pressed_handle:
            self.divide(event)

    def double_click(self, event):
        if self.pressed_handle and self.over_handle(event):
            self.fraction = 0.5
            self.schedule()
        else:
            self.fit()
        return 'break'

    def divide(self, event):
        if self.look_basis is not None or self.after_image is not None:
            x, _, width, _ = self.geometry()
            self.fraction = max(0.0, min(1.0, (event.x - x) / width))
            self.schedule()

    def hover(self, event):
        cursor = ''
        if self.look_basis is not None or self.after_image is not None:
            x, y, width, height = self.geometry()
            canvas_width, canvas_height = self.winfo_width(), self.winfo_height()
            left, top = max(x, 0), max(y, 0)
            right, bottom = min(x + width, canvas_width), min(y + height, canvas_height)
            divider = round(x + self.fraction * width)
            over_line = (left <= divider <= right and top <= event.y <= bottom and
                         abs(event.x - divider) <= HANDLE_RADIUS)
            if over_line or self.over_handle(event):
                cursor = 'sb_h_double_arrow'
        if self.cget('cursor') != cursor:
            self.configure(cursor=cursor)

    def nudge(self, delta):
        if self.look_basis is not None or self.after_image is not None:
            self.fraction = max(0.0, min(1.0, self.fraction + delta))
            self.schedule()
        return 'break'

    def pan_start(self, event):
        self.drag = (event.x, event.y, *self.pan)

    def pan_move(self, event):
        if self.drag and (self.pixel_size or self.zoom > 1):
            x, y, px, py = self.drag
            self.pan = (px + event.x - x, py + event.y - y)
            left, top, width, height = self.geometry()
            self.pan = (left - (self.winfo_width() - width) / 2, top - (self.winfo_height() - height) / 2)
            self.schedule()

    def wheel(self, event):
        if self.before_image is None:
            return
        image = self.after_image or self.before_image
        current_scale = self.display_scale(image)
        fit_scale = self.fit_scale(image)
        up = getattr(event, 'num', None) == 4 or getattr(event, 'delta', 0) > 0
        minimum = min(fit_scale, current_scale)
        maximum = max(8.0 * fit_scale, current_scale)
        new_scale = max(minimum, min(maximum, current_scale * (1.25 if up else 0.8)))
        if new_scale == current_scale:
            return
        if (current_scale > fit_scale >= new_scale) or (current_scale < fit_scale <= new_scale):
            self.fit(notice_ms=1000)
            return
        self.cancel_fit_notice()
        x, y, width, height = self.geometry()
        factor = new_scale / current_scale
        self.pixel_size = False
        self.zoom = new_scale / fit_scale
        self.pan = (
            event.x - (event.x - x) * factor - (self.winfo_width() - width * factor) / 2,
            event.y - (event.y - y) * factor - (self.winfo_height() - height * factor) / 2,
        )
        self.schedule()

    def draw(self):
        self.pending = False
        cw, ch = self.winfo_width(), self.winfo_height()
        if self.before_image is None:
            self.delete('all')
            self.layers, self.rendered, self.layer_key = (), None, None
            self.create_text(cw / 2, ch / 2, text=translate('Bild oder Ordner auswählen'),
                             fill=MUTED, font=('Segoe UI', 14))
            return
        x, y, width, height = self.geometry()
        left, top, right, bottom = max(x, 0), max(y, 0), min(x + width, cw), min(y + height, ch)
        if right <= left or bottom <= top:
            return
        size = right - left, bottom - top
        right_image = self.look_basis if self.look_basis is not None else self.after_image
        key = (x, y, width, height, left, top, size)
        if key != self.layer_key:
            self.delete('all')
            layers = []
            for source in (self.before_image, right_image):
                if source is None:
                    continue
                box = ((left-x)*source.width/width, (top-y)*source.height/height,
                       (right-x)*source.width/width, (bottom-y)*source.height/height)
                sample = source.resize(size, Image.Resampling.LANCZOS, box=box)
                if layers and self.look is not None:
                    sample = apply_look(sample, self.look)
                layers.append(sample.convert('RGB') if sample.mode != 'RGB' else sample)
            self.layers = layers
            if right_image is None:
                self.rendered = ImageTk.PhotoImage(layers[0], master=self)
                self.layers = ()
            else:
                self.rendered = tk.PhotoImage(master=self, width=size[0], height=size[1])
            self.create_image(left, top, anchor='nw', image=self.rendered)
            if right_image is not None:
                self.create_image(0, 0, image=self.handle, tags='divider_handle')
            self.last_split = self.notice_key = None
            self.layer_key = key
        if right_image is not None:
            divider = round(x + self.fraction * width)
            split = min(right, max(left, divider)) - left
            line = min(divider, right - 1) - left if left <= divider <= right else None
            self.paint_split(split, line, size)
            self.coords('divider_handle', *handle_position(divider, left, top, right, bottom))
        notice = None
        if self.pixel_size or self.zoom != 1.0:
            scale = self.display_scale(self.after_image or self.before_image)
            notice = translate('Ansicht: {0:.0f} %', scale * 100)
        elif self.fit_notice_job is not None:
            notice = translate('Ansicht: Eingepasst')
        if self.notice_key != notice:
            self.delete('zoom_notice')
            if notice:
                self.draw_zoom_notice(left, bottom, notice)
            self.notice_key = notice

    def paint_split(self, split, line, size):
        if self.last_split == (split, line):
            return
        width, height = size
        start, end = 0, width
        if self.last_split is not None:
            # Include the three shaded divider columns at both its old and new position.
            previous, _ = self.last_split
            start = max(0, min(previous, split) - 2)
            end = min(width, max(previous, split) + 2)
        strip = Image.new('RGB', (end - start, height))
        for layer, a, b in ((self.layers[0], start, split), (self.layers[1], split, end)):
            if a < b:
                strip.paste(layer.crop((a, 0, b, height)), (a - start, 0))
        if line is not None:
            draw_divider(strip, line - start)
        patch = ImageTk.PhotoImage(strip, master=self)
        self.tk.call(str(self.rendered), 'copy', str(patch), '-to', start, 0)
        self.last_split = split, line

    def draw_zoom_notice(self, left, bottom, text):
        label = self.create_text(left + 12, max(24, bottom - 12), text=text, anchor='sw',
                                 font=('Segoe UI', 10), fill=TEXT, tags='zoom_notice')
        x0, y0, x1, y1 = self.bbox(label)
        background = self.create_rectangle(x0 - 5, y0 - 2, x1 + 5, y1 + 2, fill=APP_BG,
                                           outline='', tags='zoom_notice')
        self.tag_lower(background, label)

    def destroy(self):
        self.cancel_fit_notice()
        super().destroy()
