/**
 * PunjabiSTT Main JavaScript
 */

import { showToast } from "./utils.js";

// Audio preview functionality
document.addEventListener('DOMContentLoaded', function() {
    // File input preview
    const audioFileInput = document.getElementById('audio_file');
    if (audioFileInput) {
        audioFileInput.addEventListener('change', function(e) {
            const file = e.target.files[0];
            if (file) {
                // Show file info
                const fileInfo = document.createElement('div');
                fileInfo.className = 'mt-2';
                fileInfo.innerHTML = `
                    <div class="alert alert-info">
                        <strong>File selected:</strong> ${file.name} (${formatFileSize(file.size)})
                    </div>
                `;

                // If previous info exists, remove it
                const existingInfo = audioFileInput.parentNode.querySelector('.alert');
                if (existingInfo) {
                    existingInfo.parentNode.removeChild(existingInfo);
                }

                audioFileInput.parentNode.appendChild(fileInfo);
            }
        });
    }

    // Form submission handlers
    const forms = document.querySelectorAll('form');
    forms.forEach(form => {
        form.addEventListener('submit', function(e) {
            const submitBtn = form.querySelector('button[type="submit"]');
            if (submitBtn) {
                submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm"></span> Processing...';
                submitBtn.disabled = true;
            }
        });
    });
});

// Utility functions
function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

function copyToClipboard(text) {
    navigator.clipboard.writeText(text).then(function() {
        // Show success message
        showToast('Copied to clipboard!');
    }, function(err) {
        console.error('Could not copy text: ', err);
        alert('Failed to copy to clipboard');
    });
}

function downloadText(text, filename) {
    const blob = new Blob([text], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);

    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();

    setTimeout(() => {
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    }, 100);
}
