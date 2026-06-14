export function showToast(message, type = "success") {
    const toast = document.createElement("div");
    toast.className = `toast show bg-${type}`;
    toast.innerHTML = `
        <div class="toast-header">
            <strong class="me-auto">PunjabiSTT</strong>
            <button type="button" class="btn-close" data-bs-dismiss="toast" aria-label="Close"></button>
        </div>
        <div class="toast-body">${message}</div>
    `;
    document.body.appendChild(toast);
    setTimeout(() => document.body.removeChild(toast), 3000);
}
