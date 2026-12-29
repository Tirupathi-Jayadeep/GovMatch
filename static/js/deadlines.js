// Calendar entries use only public notice data. No account or profile details leave the page.
(() => {
    const day = 86400000;
    const stamp = date => date.toISOString().slice(0, 19).replace(/[-:]/g, '') + 'Z';
    const escapeText = value => value.replace(/\\/g, '\\\\').replace(/[\r\n]+/g, '\\n')
        .replace(/[,;]/g, '\\$&').replace(/[\x00-\x1f\x7f]/g, '');

    // RFC 5545 limits physical lines to 75 octets, including continuation spaces.
    const encoder = new TextEncoder();
    function fold(line) {
        let result = '', bytes = 0;
        for (const char of line) {
            const size = encoder.encode(char).length;
            if (bytes + size > 75) {
                result += '\r\n ';
                bytes = 1;
            }
            bytes += size;
            result += char;
        }
        return result;
    }

    for (const panel of document.querySelectorAll('.deadline-calendar')) {
        const {date, time, title, id} = panel.dataset;
        const deadline = new Date(date + 'T' + (time || '23:59:59') + '+05:30');
        if (!Number.isFinite(deadline.getTime()) || deadline <= Date.now()) continue;
        const select = panel.querySelector('select');
        const button = panel.querySelector('button');
        const status = panel.querySelector('[role="status"]');
        // All-day events use the calendar's local midnight for relative alarms.
        const start = time ? deadline : new Date(date + 'T00:00:00');
        function refresh() {
            const now = Date.now();
            if (deadline <= now) {
                button.disabled = true;
                status.textContent = 'This deadline has passed.';
                return false;
            }
            for (const option of select.options) {
                option.disabled = option.value !== '0' && start - Number(option.value) * day <= now;
            }
            if (select.selectedOptions[0]?.disabled) {
                select.value = '0';
                status.textContent = 'That reminder time has passed. Choose another option or add the event alone.';
                return false;
            }
            return true;
        }
        panel.hidden = false;
        panel.addEventListener('toggle', () => { if (panel.open) refresh(); });
        select.addEventListener('change', () => { status.textContent = ''; });
        button.addEventListener('click', () => {
            if (!refresh()) return;
            const summary = 'Application deadline: ' + escapeText(title);
            const lines = [
                'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//GovMatch//Application deadlines//EN',
                'BEGIN:VEVENT', 'UID:notice-' + id + '@' + location.hostname,
                'DTSTAMP:' + stamp(new Date()), 'SUMMARY:' + summary, 'TRANSP:TRANSPARENT',
                time ? 'DTSTART:' + stamp(deadline) : 'DTSTART;VALUE=DATE:' + date.replace(/-/g, ''),
                'DESCRIPTION:' + (time ? 'Closing time ' + time.slice(0, 5) + ' IST.' :
                    'Closing time unspecified. Check the official notice.'),
            ];
            if (select.value !== '0') {
                lines.push('BEGIN:VALARM', 'ACTION:DISPLAY', 'TRIGGER:-P' + select.value + 'D',
                    'DESCRIPTION:' + summary, 'END:VALARM');
            }
            lines.push('END:VEVENT', 'END:VCALENDAR');
            const file = new Blob([lines.map(fold).join('\r\n') + '\r\n'], {type: 'text/calendar;charset=utf-8'});
            const link = document.createElement('a');
            link.href = URL.createObjectURL(file);
            link.download = 'govmatch-deadline-' + date + '.ics';
            document.body.append(link);
            link.click();
            link.remove();
            setTimeout(() => URL.revokeObjectURL(link.href), 60000);
            status.textContent = 'Open the downloaded file to finish adding the deadline.';
        });
    }
})();
