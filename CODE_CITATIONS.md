# Code Citations

This document lists all external code sources used in this project, including their licenses.

## Dashboard Template

### Source
- **Author**: Bootstrap Team
- **URL**: https://github.com/twbs/bootstrap/blob/main/site/content/docs/5.2/examples/dashboard/index.html
- **License**: MIT
- **Used in**: Dashboard layout, sidebar, and header structure

### Code Modifications
The Bootstrap dashboard template was modified to fit the PunjabiSTT user interface requirements. Modifications include:
- Customized sidebar navigation
- Added status cards
- Implemented job history and transcription forms
- Customized color scheme

## Audio Recording and Visualization

### Source
- **Author**: MDN Web Docs
- **URL**: https://developer.mozilla.org/en-US/docs/Web/API/MediaStream_Recording_API/Using_the_MediaStream_Recording_API
- **License**: CC-BY-SA 2.5
- **Used in**: Audio recording functionality in transcribe_form.html

### Code Modifications
The MediaStream Recording example was modified to:
- Add audio visualization
- Implement recording timer
- Add playback and submit functionality

## Admin Dashboard Components

### Source
- **Author**: Start Bootstrap
- **URL**: https://github.com/startbootstrap/startbootstrap-sb-admin-2
- **License**: MIT
- **Used in**: Admin panel statistics cards and user management interface

### Code Modifications
- Adapted to use with Jinja2 templates
- Integrated with FastAPI backend
- Simplified design for PunjabiSTT application

## Authentication System

The authentication system is original code created for this project, using industry best practices.
