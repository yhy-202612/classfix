"""Shared executable and COM names for Microsoft PowerPoint and WPS Presentation."""

OFFICE_EXECUTABLE = "powerpnt.exe"
POWERPOINT_PROGID = "PowerPoint.Application"

# WPS Presentation registers its own ProgIDs and also often answers the
# PowerPoint-compatible PowerPoint.Application entry. Try the compatible entry
# first, then the native WPS entries when only WPS is installed.
WPS_PROGIDS = ("KWPP.Application", "Kwpp.Application", "WPS.Application")
WPS_EXECUTABLES = ("wpp.exe", "kwpp.exe")
WPS_LAUNCHER = ("wps.exe", "wpsoffice.exe")

PRESENTATION_PROGIDS = (POWERPOINT_PROGID,) + WPS_PROGIDS
PRESENTATION_PROCESSES = frozenset({"powerpnt.exe", *WPS_EXECUTABLES})
PRESENTATION_HOST_PROCESSES = PRESENTATION_PROCESSES | frozenset(WPS_LAUNCHER)
