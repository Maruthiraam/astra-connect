#!/usr/bin/env python3
"""Capture only Gazebo's composited X11 window, never the desktop.

Uses installed libX11/libXcomposite and Pillow. No input, focus, or window changes.
The named compositor pixmap excludes other applications obscuring the window.
"""
import argparse
import ctypes as C
import ctypes.util
from pathlib import Path

from PIL import Image


class XImage(C.Structure):
    _fields_ = [('width', C.c_int), ('height', C.c_int), ('xoffset', C.c_int),
                ('format', C.c_int), ('data', C.c_void_p), ('byte_order', C.c_int),
                ('bitmap_unit', C.c_int), ('bitmap_bit_order', C.c_int),
                ('bitmap_pad', C.c_int), ('depth', C.c_int), ('bytes_per_line', C.c_int),
                ('bits_per_pixel', C.c_int), ('red_mask', C.c_ulong),
                ('green_mask', C.c_ulong), ('blue_mask', C.c_ulong)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('window', type=lambda v: int(v, 0))
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    x = C.CDLL(ctypes.util.find_library('X11'))
    composite = C.CDLL(ctypes.util.find_library('Xcomposite'))
    x.XOpenDisplay.restype = C.c_void_p
    x.XOpenDisplay.argtypes = [C.c_char_p]
    display = x.XOpenDisplay(None)
    assert display, 'X11 display unavailable'
    x.XFetchName.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(C.c_char_p)]
    name = C.c_char_p()
    assert x.XFetchName(display, args.window, C.byref(name))
    assert name.value == b'Gazebo', name.value
    composite.XCompositeNameWindowPixmap.argtypes = [C.c_void_p, C.c_ulong]
    composite.XCompositeNameWindowPixmap.restype = C.c_ulong
    # Window managers composite the decoration frame, not its client child.
    tree_root, parent = C.c_ulong(), C.c_ulong()
    children, count = C.POINTER(C.c_ulong)(), C.c_uint()
    x.XQueryTree.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(C.c_ulong),
                            C.POINTER(C.c_ulong), C.POINTER(C.POINTER(C.c_ulong)),
                            C.POINTER(C.c_uint)]
    assert x.XQueryTree(display, args.window, C.byref(tree_root), C.byref(parent),
                        C.byref(children), C.byref(count))
    capture = parent.value if parent.value != tree_root.value else args.window
    pixmap = composite.XCompositeNameWindowPixmap(display, capture)
    root, xpos, ypos = C.c_ulong(), C.c_int(), C.c_int()
    width, height, border, depth = (C.c_uint() for _ in range(4))
    x.XGetGeometry.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(C.c_ulong),
                              C.POINTER(C.c_int), C.POINTER(C.c_int),
                              *([C.POINTER(C.c_uint)] * 4)]
    assert x.XGetGeometry(display, pixmap, C.byref(root), C.byref(xpos), C.byref(ypos),
                          C.byref(width), C.byref(height), C.byref(border), C.byref(depth))
    x.XGetImage.argtypes = [C.c_void_p, C.c_ulong, C.c_int, C.c_int,
                           C.c_uint, C.c_uint, C.c_ulong, C.c_int]
    x.XGetImage.restype = C.POINTER(XImage)
    ptr = x.XGetImage(display, pixmap, 0, 0, width.value, height.value, C.c_ulong(-1), 2)
    assert ptr
    image = ptr.contents
    assert image.bits_per_pixel == 32 and image.byte_order == 0
    masks = (image.red_mask, image.green_mask, image.blue_mask)
    # XGetImage on a pixmap has no Visual and can return zero channel masks.
    # Obtain the default screen's actual TrueColor masks in that case.
    if masks == (0, 0, 0):
        class Visual(C.Structure):
            _fields_ = [('ext_data', C.c_void_p), ('visualid', C.c_ulong),
                        ('visual_class', C.c_int), ('red_mask', C.c_ulong),
                        ('green_mask', C.c_ulong), ('blue_mask', C.c_ulong)]
        x.XDefaultScreen.argtypes = [C.c_void_p]
        x.XDefaultVisual.argtypes = [C.c_void_p, C.c_int]
        x.XDefaultVisual.restype = C.POINTER(Visual)
        visual = x.XDefaultVisual(display, x.XDefaultScreen(display)).contents
        masks = (visual.red_mask, visual.green_mask, visual.blue_mask)
    assert masks == (0xff0000, 0xff00, 0xff), masks
    data = C.string_at(image.data, image.bytes_per_line * image.height)
    png = Image.frombytes('RGB', (image.width, image.height), data,
                          'raw', 'BGRX', image.bytes_per_line, 1)
    with args.output.open('xb') as stream:
        png.save(stream, format='PNG')
    print(f'Gazebo-only compositor capture: {args.output} {png.size}')
    x.XDestroyImage.argtypes = [C.POINTER(XImage)]
    x.XDestroyImage(ptr)
    x.XFreePixmap.argtypes = [C.c_void_p, C.c_ulong]
    x.XFreePixmap(display, pixmap)
    x.XCloseDisplay.argtypes = [C.c_void_p]
    x.XCloseDisplay(display)


if __name__ == '__main__':
    main()
