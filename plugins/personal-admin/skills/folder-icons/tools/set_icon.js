ObjC.import('AppKit');
function run(a){ const img=$.NSImage.alloc.initWithContentsOfFile(a[0]); return $.NSWorkspace.sharedWorkspace.setIconForFileOptions(img,a[1],0) ? 'set' : 'FAILED'; }
