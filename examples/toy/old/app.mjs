// The shipped version of a toy "app": it turns a queue of events into the lines a user gets.
export function createApp() {
    return {
        lines(events) { return events.map(e => this.format(e)); },
        format(e) { return `${e.kind} ${e.value}`; },
    };
}
