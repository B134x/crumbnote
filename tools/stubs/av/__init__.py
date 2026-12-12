"""Stands in for PyAV in the built program.

faster-whisper loads PyAV to decode audio files. Crumbnote decodes with ffmpeg and hands it the samples,
and PyAV's Windows package carries x264 and x265 under the GPL, so the program is built without it.
"""
