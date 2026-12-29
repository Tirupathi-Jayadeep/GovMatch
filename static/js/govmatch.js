/**
 * GovMatch Application Scripts (Strict CSP Compliant — Zero Inline Handlers)
 */

function toggleSection(id) {
    const el = document.getElementById(id);
    if (!el) return;
    el.style.display = (el.style.display === 'none' || el.style.display === '') ? 'block' : 'none';
}

function updateAgeRelaxationNotice() {
    const catEl = document.getElementById('category');
    if (!catEl) return;
    const cat = catEl.value;
    const isPwd = document.querySelector('input[name="pwd"]:checked')?.value === 'true';
    const isEsm = document.querySelector('input[name="ex_serviceman"]:checked')?.value === 'true';
    const infoLine = document.getElementById('relaxation-info-line');
    const summaryCat = document.getElementById('summary-category-val');

    const lines = [];
    let summaryText = cat || 'Not Specified';

    if (cat === 'OBC') {
        lines.push('OBC relaxation: +3 years');
        summaryText = 'OBC – Non-Creamy Layer';
    } else if (cat === 'SC') {
        lines.push('SC relaxation: +5 years');
    } else if (cat === 'ST') {
        lines.push('ST relaxation: +5 years');
    }

    if (isPwd) lines.push('PwD relaxation: +10/+13/+15 years (DoPT)');
    if (isEsm) lines.push('ESM: Military service years + 3 (requires verification)');

    if (summaryCat) summaryCat.textContent = summaryText;

    if (infoLine) {
        if (lines.length) {
            infoLine.textContent = lines.join(' • ');
        } else if (cat) {
            infoLine.textContent = `${cat} category: Standard age limit`;
        } else {
            infoLine.textContent = 'Select category to preview age relaxation';
        }
        infoLine.style.display = 'inline-block';
    }
}

function syncSectorChips() {
    const container = document.getElementById('sector-tags-container');
    const hiddenInput = document.getElementById('preferred_sectors_input');
    if (!container || !hiddenInput) return;
    const activeChips = container.querySelectorAll('.tag-chip-btn.active');
    const sectors = Array.from(activeChips).map((chip) => chip.getAttribute('data-sector-chip') || chip.textContent.trim());
    hiddenInput.value = sectors.join(', ');
}

document.addEventListener('DOMContentLoaded', () => {
    const plan = document.querySelector('.study-plan');
    const notes = document.querySelector('#id_application_notes');
    const tracking = document.querySelector('#id_status');
    if (plan && notes && tracking) {
        const tasks = Array.from(plan.querySelectorAll('input[type=checkbox]'));
        const output = plan.querySelector('output');
        const entry = task => '[Done] ' + task.parentElement.textContent.trim();
        function syncPlan() {
            const lines = new Set(notes.value.split('\n'));
            for (const task of tasks) task.checked = lines.has(entry(task));
            plan.disabled = tracking.value !== 'applied';
            output.textContent = plan.disabled ? 'Select Applied to edit the checklist.' :
                tasks.filter(task => task.checked).length + ' of ' + tasks.length + ' completed';
        }
        for (const task of tasks) {
            task.addEventListener('change', () => {
                const line = entry(task);
                const next = task.checked ?
                    notes.value + (notes.value && !notes.value.endsWith('\n') ? '\n' : '') + line :
                    notes.value.split('\n').filter(text => text !== line).join('\n');
                if (notes.maxLength >= 0 && next.length > notes.maxLength) {
                    syncPlan();
                    output.textContent = 'Shorten your notes before adding this task.';
                    return;
                }
                notes.value = next;
                syncPlan();
            });
        }
        notes.addEventListener('input', syncPlan);
        tracking.addEventListener('change', syncPlan);
        plan.hidden = false;
        syncPlan();
    }
    // Generic section toggle buttons
    document.querySelectorAll('[data-toggle-target]').forEach((btn) => {
        btn.addEventListener('click', () => {
            const targetId = btn.getAttribute('data-toggle-target');
            if (targetId) toggleSection(targetId);
        });
    });

    // Live summary inputs
    document.querySelectorAll('[data-summary-target]').forEach((inputEl) => {
        inputEl.addEventListener('input', () => {
            const targetId = inputEl.getAttribute('data-summary-target');
            const targetEl = document.getElementById(targetId);
            if (targetEl) {
                targetEl.textContent = inputEl.value.trim() || 'Not Specified';
            }
        });
    });

    // Age relaxation preview triggers
    document.querySelectorAll('[data-age-trigger]').forEach((el) => {
        el.addEventListener('change', updateAgeRelaxationNotice);
    });
    if (document.getElementById('category')) {
        updateAgeRelaxationNotice();
    }

    // Sector preference chips
    document.querySelectorAll('[data-sector-chip]').forEach((chip) => {
        chip.addEventListener('click', () => {
            chip.classList.toggle('active');
            syncSectorChips();
        });
    });

    // OTP 30-second resend countdown
    const timerEl = document.getElementById('timer');
    const countdownWrap = document.getElementById('countdown-wrap');
    const resendForm = document.getElementById('resend-form');
    if (timerEl && countdownWrap && resendForm) {
        let timeLeft = 30;
        const interval = setInterval(() => {
            timeLeft -= 1;
            timerEl.textContent = String(Math.max(0, timeLeft));
            if (timeLeft <= 0) {
                clearInterval(interval);
                countdownWrap.style.display = 'none';
                resendForm.style.display = 'block';
            }
        }, 1000);
    }
});
