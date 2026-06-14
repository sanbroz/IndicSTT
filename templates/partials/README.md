# Template Partials

This directory contains partial template fragments that can be included in multiple pages.

## Usage

```jinja
{% include "partials/header_content.html" %}
```

## Difference from Components

In this project:
- **Components**: Larger, self-contained UI elements (sidebar, footer, etc.)
- **Partials**: Smaller, context-specific template fragments (form fields, alert messages, etc.)
