"""Records docs/assets/demo-terminal.gif from real OmniSave output on the made-up demo library.

  python3 docs/demo/make_terminal_gif.py        (needs Pillow: pip install pillow)

It clones nothing and touches no real data: it runs ./omnisave in a throwaway home folder holding
only `./omnisave demo`'s five made-up saves, replaces that folder's path with ~, and draws each
command and its actual output as frames of a GIF.
"""
import os, shutil, subprocess, sys, tempfile, textwrap
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'docs', 'assets', 'demo-terminal.gif')
FONT = next((p for p in ['/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf',
                         '/System/Library/Fonts/Menlo.ttc', 'C:/Windows/Fonts/consola.ttf'] if os.path.exists(p)), None)
W, H, PAD, LH, SIZE, COLS, ROWS = 980, 470, 18, 19, 14, 104, 21
BG, FG, DIM, CMD, CITE, BAR = (13, 17, 23), (201, 209, 217), (139, 148, 158), (126, 231, 135), (121, 192, 255), (22, 27, 34)

SCENES = [
    ('Try it on five made-up saves', [['./omnisave', 'demo'], ['./omnisave', 'stats']]),
    ('Connect your AI apps', [['./omnisave', 'setup']]),
    ('Claude Desktop, one command', [['./omnisave', 'setup', 'claude-desktop']]),
    ('ChatGPT desktop app, one command', [['./omnisave', 'setup', 'chatgpt']]),
    ('What Claude or ChatGPT gets back: cited passages, a few hundred tokens', [['./omnisave', 'ask', 'how', 'do', 'I', 'evaluate', 'a', 'RAG', 'system']]),
]
CUT = {('./omnisave', 'setup', 'chatgpt'): 5}


def record():
    home = tempfile.mkdtemp(prefix='omnisave-demo-')
    try:
        os.makedirs(os.path.join(home, '.config', 'Claude'))
        os.makedirs(os.path.join(home, '.codex'))
        env = dict(os.environ, HOME=home, OMNISAVE_DATA=os.path.join(home, '.omnisave-demo'))
        env.pop('OMNISAVE_MODEL', None)
        scenes = []
        for title, cmds in SCENES:
            blocks = []
            for cmd in cmds:
                r = subprocess.run([sys.executable] + cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
                text = (r.stdout + r.stderr).replace(home, '~').replace(ROOT, '~/OmniSave-AI').rstrip('\n')
                lines = text.splitlines()[:CUT.get(tuple(cmd))] if tuple(cmd) in CUT else text.splitlines()
                wrapped = []
                for l in lines:
                    wrapped += textwrap.wrap(l, COLS, subsequent_indent='  ') or ['']
                blocks.append((' '.join(cmd), wrapped))
            scenes.append((title, blocks))
        return scenes
    finally:
        shutil.rmtree(home, ignore_errors=True)


def draw(font, title, shown, typing=None):
    img = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 34], fill=BAR)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([16 + i * 20, 11, 28 + i * 20, 23], fill=c)
    d.text((W // 2, 17), f'OmniSave  ·  {title}', font=font, fill=DIM, anchor='mm')
    rows = []
    for cmd, out in shown:
        rows.append(('$ ' + cmd, CMD))
        rows += [(l, CITE if l.startswith('[') else FG) for l in out]
        rows.append(('', FG))
    if typing is not None:
        rows.append(('$ ' + typing + '▌', CMD))
    rows = rows[-ROWS:]
    for i, (text, color) in enumerate(rows):
        d.text((PAD, 46 + i * LH), text, font=font, fill=color)
    d.text((W - PAD, H - 14), 'made-up demo data', font=font, fill=DIM, anchor='rm')
    return img


def main():
    font = ImageFont.truetype(FONT, SIZE)
    frames, durations = [], []
    for title, blocks in record():
        shown = []
        for cmd, out in blocks:
            for n in range(0, len(cmd) + 1, 2):
                frames.append(draw(font, title, shown, cmd[:n])); durations.append(45)
            frames.append(draw(font, title, shown, cmd)); durations.append(350)
            shown.append((cmd, out))
            frames.append(draw(font, title, shown)); durations.append(1400 + 120 * len(out))
        durations[-1] += 1600
    keep = [f for f, ms in zip(frames, durations) if ms > 1000]  # one finished frame per command
    sheet = Image.new('RGB', (W, H * len(keep)))
    for i, f in enumerate(keep):
        sheet.paste(f, (0, i * H))
    ref = sheet.quantize(colors=64, method=Image.Quantize.MEDIANCUT)
    pal = [f.quantize(palette=ref, dither=Image.Dither.NONE) for f in frames]
    pal[0].save(OUT, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True, disposal=1)
    print(f'{OUT}: {len(frames)} frames, {sum(durations) / 1000:.1f} s, {os.path.getsize(OUT) // 1024} KB')


if __name__ == '__main__':
    main()
