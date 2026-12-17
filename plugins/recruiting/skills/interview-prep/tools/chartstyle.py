"""House chart style for Dana's problem sets and research PDFs (matplotlib).

Usage:
    import sys; sys.path.insert(0, '<this folder>'); import chartstyle as cs
    fig, ax = cs.figure('The curve is positive again', 'Treasury 10-year minus 2-year, percentage points')
    cs.line(ax, dates, values, 'Spread', 0, fmt='{:+.2f}')
    cs.recessions(ax, usrec_dates, usrec_values)   # optional grey bands
    cs.ref(ax, 0, 'Inverted below zero')           # optional reference line
    cs.finish(fig, ax, 'Source: FRED T10Y2Y, data through Dec 16, 2026.', 'out.png')

Rules it enforces: takeaway title + plain subtitle (units), one y-axis, thin 2px lines, the latest value
labeled at the line's end, a legend only when there are 2+ series, hairline solid horizontal grid, no box,
muted text, the source line inside the figure, 200 dpi. Colors are a validated categorical order
(blue, orange, aqua, yellow, magenta, green, violet, red); slot 0 is always the headline series.
"""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

SERIES = ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300', '#6250d6', '#e34948']
INK, INK2, MUTED, GRID, SURFACE, BAND = '#0b0b0b', '#52514e', '#8a8984', '#e6e5e1', '#ffffff', '#efeeea'

plt.rcParams.update({
    'font.family': ['Arial', 'DejaVu Sans'], 'font.size': 9.5,
    'axes.edgecolor': GRID, 'axes.labelcolor': INK2, 'axes.titlesize': 12, 'axes.linewidth': 0.8,
    'xtick.color': INK2, 'ytick.color': INK2, 'xtick.labelsize': 8.5, 'ytick.labelsize': 8.5,
    'xtick.major.size': 0, 'ytick.major.size': 0, 'xtick.major.pad': 5, 'ytick.major.pad': 5,
    'figure.facecolor': SURFACE, 'axes.facecolor': SURFACE, 'savefig.facecolor': SURFACE,
    'legend.frameon': False, 'legend.fontsize': 8.5, 'lines.solid_capstyle': 'round',
})


def figure(title, subtitle='', size=(7.2, 3.6)):
    fig, ax = plt.subplots(figsize=size)
    fig.subplots_adjust(left=0.08, right=0.89, top=0.74, bottom=0.15)
    fig.text(0.08, 0.95, title, fontsize=12.5, fontweight='bold', color=INK, ha='left', va='top')
    if subtitle:
        fig.text(0.08, 0.88, subtitle, fontsize=9, color=INK2, ha='left', va='top')
    for s in ('top', 'right', 'left'):
        ax.spines[s].set_visible(False)
    ax.spines['bottom'].set_color('#c9c8c3')
    ax.grid(axis='y', color=GRID, linewidth=0.7)
    ax.grid(axis='x', visible=False)
    ax.set_axisbelow(True)
    return fig, ax


def line(ax, x, y, label=None, slot=0, fmt='{:.2f}', endlabel=True, width=None, alpha=1.0):
    x, y = list(x), list(y)
    if width is None: width = 2.0 if len(x) < 400 else (1.3 if len(x) < 3000 else 1.0)  # dense daily data reads better thin
    ax.plot(x, y, color=SERIES[slot % 8], linewidth=width, label=label, alpha=alpha, zorder=3)
    if endlabel and len(x):
        ax.plot([x[-1]], [y[-1]], 'o', ms=4.5, color=SERIES[slot % 8], mec=SURFACE, mew=1.2, zorder=4)
        ax.annotate(fmt.format(y[-1]), (x[-1], y[-1]), xytext=(6, 0), textcoords='offset points',
                    va='center', ha='left', fontsize=8.5, color=INK, fontweight='bold', annotation_clip=False)


def bars(ax, labels, values, slot=0, fmt='{:.1f}', highlight=None, horizontal=True):
    """Bar chart with values at the bar ends. highlight: index of one bar to color; the rest go muted grey."""
    cols = [SERIES[slot] if (highlight is None or i == highlight) else '#b9b8b2' for i in range(len(values))]
    if horizontal:
        pos = range(len(values))[::-1]
        ax.barh(list(pos), values, color=cols, height=0.62, zorder=3)
        ax.set_yticks(list(pos)); ax.set_yticklabels(labels)
        ax.grid(axis='y', visible=False); ax.grid(axis='x', color=GRID, linewidth=0.7)
        for p, v in zip(pos, values):
            ax.annotate(fmt.format(v), (v, p), xytext=(4 if v >= 0 else -4, 0), textcoords='offset points',
                        va='center', ha='left' if v >= 0 else 'right', fontsize=8.5, color=INK)
    else:
        ax.bar(range(len(values)), values, color=cols, width=0.62, zorder=3)
        ax.set_xticks(range(len(values))); ax.set_xticklabels(labels)
        for p, v in enumerate(values):
            ax.annotate(fmt.format(v), (p, v), xytext=(0, 3 if v >= 0 else -3), textcoords='offset points',
                        ha='center', va='bottom' if v >= 0 else 'top', fontsize=8.5, color=INK)
    ax.axhline(0, color='#c9c8c3', linewidth=0.8) if not horizontal else ax.axvline(0, color='#c9c8c3', linewidth=0.8)


def recessions(ax, dates, flags, label='Recession'):
    """Grey bands where flags == 1 (e.g. FRED USREC). Draws behind the lines."""
    on, start, first = False, None, True
    for d, f in zip(dates, flags):
        if f and not on: start, on = d, True
        elif not f and on:
            ax.axvspan(start, d, color=BAND, zorder=0, lw=0, label=label if first else None); on, first = False, False
    if on: ax.axvspan(start, dates[-1], color=BAND, zorder=0, lw=0, label=label if first else None)


def ref(ax, y, text='', horizontal=True):
    """Reference line (average, zero, threshold): solid hairline in muted ink with a small label."""
    if horizontal:
        ax.axhline(y, color=MUTED, linewidth=0.9, zorder=2)
        if text: ax.annotate(text, (0.005, y), xycoords=('axes fraction', 'data'), xytext=(0, 3),
                             textcoords='offset points', fontsize=8, color=INK2, va='bottom',
                             bbox=dict(boxstyle='square,pad=0.15', fc=SURFACE, ec='none', alpha=0.85), zorder=5)
    else:
        ax.axvline(y, color=MUTED, linewidth=0.9, zorder=2)
        if text: ax.annotate(text, (y, 0.98), xycoords=('data', 'axes fraction'), xytext=(3, 0),
                             textcoords='offset points', fontsize=8, color=INK2, va='top')


def event(ax, x, text):
    """Mark a dated event (a decision, a release) with a thin vertical line and a short label."""
    ref(ax, x, text, horizontal=False)


def date_axis(ax, span_years=None):
    if span_years is None:
        lo, hi = ax.get_xlim(); span_years = (hi - lo) / 365.25
    if span_years > 12: loc, f = mdates.YearLocator(5), '%Y'
    elif span_years > 4: loc, f = mdates.YearLocator(1), '%Y'
    elif span_years > 1.2: loc, f = mdates.MonthLocator(bymonth=[1, 7]), '%b %Y'
    elif span_years > 0.3: loc, f = mdates.MonthLocator(), '%b %Y'
    else: loc, f = mdates.WeekdayLocator(byweekday=0, interval=1), '%b %-d'
    ax.xaxis.set_major_locator(loc); ax.xaxis.set_major_formatter(mdates.DateFormatter(f))


def finish(fig, ax, source, out, ylabel_fmt=None, legend=None):
    """legend: None = automatic (shown when 2+ labeled series), True/False to force."""
    h, l = ax.get_legend_handles_labels()
    n = len([x for x in l if x and not x.startswith('_')])
    if legend or (legend is None and n >= 2):
        ax.legend(loc='lower left', bbox_to_anchor=(0, 1.0), ncol=min(n, 4), handlelength=1.4, borderaxespad=0.2, columnspacing=1.6)
    if ylabel_fmt: ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: ylabel_fmt.format(v)))
    try:
        if isinstance(ax.get_xlim()[0], float) and ax.xaxis.get_major_formatter().__class__.__name__ in ('AutoDateFormatter', 'ConciseDateFormatter'):
            date_axis(ax)
    except Exception:
        pass
    fig.text(0.08, 0.03, source, fontsize=7.5, color=MUTED, ha='left', va='bottom')
    fig.savefig(out, dpi=200)
    plt.close(fig)
    return out
