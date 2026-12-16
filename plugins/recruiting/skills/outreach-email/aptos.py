"""Lets Mail see the Aptos font that ships inside Word, for this login session only (nothing is copied)."""
import ctypes as c, os
DIR = "/Applications/Microsoft Word.app/Contents/Resources/DFonts/"
def register():
    cf = c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    ct = c.CDLL("/System/Library/Frameworks/CoreText.framework/CoreText")
    cf.CFURLCreateFromFileSystemRepresentation.restype = c.c_void_p
    cf.CFURLCreateFromFileSystemRepresentation.argtypes = [c.c_void_p, c.c_char_p, c.c_long, c.c_bool]
    ct.CTFontManagerRegisterFontsForURL.argtypes = [c.c_void_p, c.c_uint32, c.c_void_p]
    ct.CTFontManagerRegisterFontsForURL.restype = c.c_bool
    r = {}
    for n in ("Aptos.ttf", "Aptos-Bold.ttf", "Aptos-Italic.ttf"):
        p = (DIR + n).encode()
        r[n] = os.path.exists(p) and ct.CTFontManagerRegisterFontsForURL(cf.CFURLCreateFromFileSystemRepresentation(None, p, len(p), False), 3, None)
    return r
if __name__ == "__main__": print(register())
