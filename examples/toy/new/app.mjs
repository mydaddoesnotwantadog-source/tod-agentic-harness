// The new version: two new rules, each behind a seam (one small method per decision) that the registry can switch off.
export function createApp() {
    return {
        lines(events) { return events.filter(e => this.keep(e)).map(e => this.format(e)); },
        // Seam for switch D: drop a repeated event. Off: keep everything, as shipped.
        keep(e) { return !e.repeat; },
        // Seam for switch U: urgent events are upper case. Off: as shipped.
        format(e) { const s = `${e.kind} ${e.value}`; return this.urgent(e) ? s.toUpperCase() : s; },
        urgent(e) { return e.value > 8; },
    };
}
