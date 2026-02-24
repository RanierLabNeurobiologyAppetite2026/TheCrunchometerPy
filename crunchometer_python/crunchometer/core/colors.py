"""
Color definitions for The Crunchometer category behaviors.

This module provides standardized RGB colors for all feeding behavior categories
in multiple formats (hex, RGB 0-1, RGB 0-255, matplotlib-compatible).

Single source of truth for all color values across the application.
"""

from typing import Dict, Tuple, Union
import numpy as np


# ============================================================================
# MASTER COLOR DEFINITIONS (RGB 0-1 scale)
# ============================================================================
# These are the authoritative color values. All other formats are derived
# from these values.

CATEGORY_COLORS_RGB_01 = {
    'ARTIFACT': (0.5, 0.5, 0.5),      # #7F7F7F - Medium gray (neutral, to discard)
    'CHOW': (0.93, 0.69, 0.13),       # #EDAF21 - Mustard yellow/gold (standard pellets)
    'HFD': (0.7, 0.2, 0.2),           # #B23333 - Dark red (alert/high calorie/fat)
    'GNAWING': (0.2, 0.2, 0.2),       # #333333 - Very dark gray (mechanical behavior)
}


# ============================================================================
# HEX FORMAT (for PyQt StyleSheets, CSS)
# ============================================================================

CATEGORY_COLORS_HEX = {
    'ARTIFACT': '#7F7F7F',
    'CHOW': '#EDAF21',
    'HFD': '#B23333',
    'GNAWING': '#333333',
}


# ============================================================================
# RGB 0-255 FORMAT (for OpenCV, PIL, integer operations)
# ============================================================================

CATEGORY_COLORS_RGB_255 = {
    'ARTIFACT': (127, 127, 127),
    'CHOW': (237, 175, 33),
    'HFD': (178, 51, 51),
    'GNAWING': (51, 51, 51),
}


# ============================================================================
# MATPLOTLIB-COMPATIBLE FORMAT (for plots and visualizations)
# ============================================================================
# Using hex values for exact color matching (more precise than named colors)

CATEGORY_COLORS_MATPLOTLIB = {
    'ARTIFACT': '#7F7F7F',
    'CHOW': '#EDAF21',
    'HFD': '#B23333',
    'GNAWING': '#333333',
}


# ============================================================================
# NUMERIC CODE MAPPING (for compatibility with existing code)
# ============================================================================
# Maps numeric codes to category names
# 0 = Artifact, 1 = Chow, 2 = HFD, 3 = Gnawing

CODE_TO_CATEGORY = {
    0: 'ARTIFACT',
    1: 'CHOW',
    2: 'HFD',
    3: 'GNAWING',
}

CATEGORY_TO_CODE = {
    'ARTIFACT': 0,
    'CHOW': 1,
    'HFD': 2,
    'GNAWING': 3,
}


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def rgb_01_to_hex(rgb: Tuple[float, float, float]) -> str:
    """
    Convert RGB (0-1) to hex format.

    Parameters
    ----------
    rgb : tuple of float
        RGB values in 0-1 range (r, g, b)

    Returns
    -------
    str
        Hex color string (e.g., '#7F7F7F')

    Examples
    --------
    >>> rgb_01_to_hex((0.5, 0.5, 0.5))
    '#7F7F7F'
    """
    r, g, b = rgb
    return f'#{int(r*255):02X}{int(g*255):02X}{int(b*255):02X}'


def rgb_01_to_255(rgb: Tuple[float, float, float]) -> Tuple[int, int, int]:
    """
    Convert RGB (0-1) to RGB (0-255).

    Parameters
    ----------
    rgb : tuple of float
        RGB values in 0-1 range (r, g, b)

    Returns
    -------
    tuple of int
        RGB values in 0-255 range (r, g, b)

    Examples
    --------
    >>> rgb_01_to_255((0.5, 0.5, 0.5))
    (127, 127, 127)
    """
    return tuple(int(c * 255) for c in rgb)


def hex_to_rgb_01(hex_color: str) -> Tuple[float, float, float]:
    """
    Convert hex color to RGB (0-1).

    Parameters
    ----------
    hex_color : str
        Hex color string (e.g., '#7F7F7F' or '7F7F7F')

    Returns
    -------
    tuple of float
        RGB values in 0-1 range (r, g, b)

    Examples
    --------
    >>> hex_to_rgb_01('#7F7F7F')
    (0.498, 0.498, 0.498)
    """
    # Remove '#' if present
    hex_color = hex_color.lstrip('#')

    # Convert to RGB 0-255
    r = int(hex_color[0:2], 16)
    g = int(hex_color[2:4], 16)
    b = int(hex_color[4:6], 16)

    # Convert to 0-1 range
    return (r / 255.0, g / 255.0, b / 255.0)


def get_color(category: str, format: str = 'hex') -> Union[str, Tuple]:
    """
    Get color for a category in specified format.

    Parameters
    ----------
    category : str
        Category name: 'ARTIFACT', 'CHOW', 'HFD', or 'GNAWING'
        (case-insensitive)
    format : str, optional
        Output format: 'hex', 'rgb01', 'rgb255', or 'matplotlib'
        Default: 'hex'

    Returns
    -------
    str or tuple
        Color in requested format

    Raises
    ------
    ValueError
        If category or format is invalid

    Examples
    --------
    >>> get_color('CHOW', 'hex')
    '#EDB021'
    >>> get_color('hfd', 'rgb01')
    (0.7, 0.2, 0.2)
    >>> get_color('Gnawing', 'rgb255')
    (51, 51, 51)
    """
    # Format mapping
    format_map = {
        'hex': CATEGORY_COLORS_HEX,
        'rgb01': CATEGORY_COLORS_RGB_01,
        'rgb255': CATEGORY_COLORS_RGB_255,
        'matplotlib': CATEGORY_COLORS_MATPLOTLIB,
    }

    if format not in format_map:
        raise ValueError(
            f"Unknown format: {format}. "
            f"Valid formats: {list(format_map.keys())}"
        )

    # Normalize category name to uppercase
    category_upper = category.upper()

    if category_upper not in format_map[format]:
        raise ValueError(
            f"Unknown category: {category}. "
            f"Valid categories: {list(CATEGORY_COLORS_HEX.keys())}"
        )

    return format_map[format][category_upper]


def get_all_colors(format: str = 'hex') -> Dict[str, Union[str, Tuple]]:
    """
    Get all category colors in specified format.

    Parameters
    ----------
    format : str, optional
        Output format: 'hex', 'rgb01', 'rgb255', or 'matplotlib'
        Default: 'hex'

    Returns
    -------
    dict
        Dictionary mapping category names to colors
        Keys: 'ARTIFACT', 'CHOW', 'HFD', 'GNAWING'

    Raises
    ------
    ValueError
        If format is invalid

    Examples
    --------
    >>> colors = get_all_colors('hex')
    >>> colors['CHOW']
    '#EDB021'
    """
    format_map = {
        'hex': CATEGORY_COLORS_HEX,
        'rgb01': CATEGORY_COLORS_RGB_01,
        'rgb255': CATEGORY_COLORS_RGB_255,
        'matplotlib': CATEGORY_COLORS_MATPLOTLIB,
    }

    if format not in format_map:
        raise ValueError(
            f"Unknown format: {format}. "
            f"Valid formats: {list(format_map.keys())}"
        )

    # Return a copy to prevent external modification
    return format_map[format].copy()


def get_colors_numpy_array(
    format: str = 'rgb01',
    order: list = None
) -> np.ndarray:
    """
    Get colors as numpy array for vectorized operations.

    Parameters
    ----------
    format : str, optional
        Output format: 'rgb01' or 'rgb255'
        Default: 'rgb01'
    order : list of str, optional
        Order of categories. Default: ['ARTIFACT', 'CHOW', 'HFD', 'GNAWING']

    Returns
    -------
    np.ndarray
        Array of shape (N, 3) where N is number of categories
        Each row is [R, G, B] for one category

    Raises
    ------
    ValueError
        If format is unsupported for numpy arrays

    Examples
    --------
    >>> colors = get_colors_numpy_array('rgb01')
    >>> colors.shape
    (4, 3)
    >>> colors[1]  # CHOW
    array([0.93, 0.69, 0.13])
    """
    if format == 'rgb01':
        colors_dict = CATEGORY_COLORS_RGB_01
    elif format == 'rgb255':
        colors_dict = CATEGORY_COLORS_RGB_255
    else:
        raise ValueError(
            f"Unsupported format for numpy array: {format}. "
            f"Use 'rgb01' or 'rgb255'"
        )

    # Default order
    if order is None:
        order = ['ARTIFACT', 'CHOW', 'HFD', 'GNAWING']

    # Build array
    return np.array([colors_dict[cat] for cat in order])


def get_color_by_code(code: int, format: str = 'hex') -> Union[str, Tuple]:
    """
    Get color by numeric code (0=Artifact, 1=Chow, 2=HFD, 3=Gnawing).

    Parameters
    ----------
    code : int
        Numeric category code (0-3)
    format : str, optional
        Output format: 'hex', 'rgb01', 'rgb255', or 'matplotlib'
        Default: 'hex'

    Returns
    -------
    str or tuple
        Color in requested format

    Raises
    ------
    ValueError
        If code is invalid

    Examples
    --------
    >>> get_color_by_code(1, 'hex')  # CHOW
    '#EDB021'
    """
    if code not in CODE_TO_CATEGORY:
        raise ValueError(
            f"Unknown code: {code}. "
            f"Valid codes: {list(CODE_TO_CATEGORY.keys())}"
        )

    category = CODE_TO_CATEGORY[code]
    return get_color(category, format)


# ============================================================================
# CONVENIENCE FUNCTIONS FOR COMMON USE CASES
# ============================================================================

def get_matplotlib_color_dict() -> Dict[str, str]:
    """
    Get color dict optimized for matplotlib plotting.

    Returns dict with uppercase category names mapped to hex colors,
    which matplotlib can use directly.

    Returns
    -------
    dict
        Category names → hex colors

    Examples
    --------
    >>> colors = get_matplotlib_color_dict()
    >>> plt.plot(x, y, color=colors['CHOW'])
    """
    return get_all_colors('matplotlib')


def get_qt_stylesheet_color(category: str) -> str:
    """
    Get color formatted for PyQt StyleSheet.

    Parameters
    ----------
    category : str
        Category name

    Returns
    -------
    str
        Hex color string ready for StyleSheet

    Examples
    --------
    >>> color = get_qt_stylesheet_color('HFD')
    >>> button.setStyleSheet(f"background-color: {color};")
    """
    return get_color(category, 'hex')


def get_opencv_bgr_color(category: str) -> Tuple[int, int, int]:
    """
    Get color in BGR format for OpenCV.

    OpenCV uses BGR order instead of RGB. This function returns
    the color in the correct format for cv2 drawing functions.

    Parameters
    ----------
    category : str
        Category name

    Returns
    -------
    tuple of int
        (B, G, R) values in 0-255 range

    Examples
    --------
    >>> bgr = get_opencv_bgr_color('CHOW')
    >>> cv2.rectangle(img, (x1, y1), (x2, y2), bgr, 2)
    """
    rgb = get_color(category, 'rgb255')
    return (rgb[2], rgb[1], rgb[0])  # Reverse to BGR


# ============================================================================
# MODULE-LEVEL VALIDATION
# ============================================================================

def _validate_colors():
    """Validate that all color definitions are consistent."""
    # Check that all formats have same categories
    categories = set(CATEGORY_COLORS_RGB_01.keys())
    assert categories == set(CATEGORY_COLORS_HEX.keys())
    assert categories == set(CATEGORY_COLORS_RGB_255.keys())
    assert categories == set(CATEGORY_COLORS_MATPLOTLIB.keys())

    # Check RGB 0-1 to hex conversion
    for cat in categories:
        rgb01 = CATEGORY_COLORS_RGB_01[cat]
        hex_expected = CATEGORY_COLORS_HEX[cat]
        hex_computed = rgb_01_to_hex(rgb01)
        assert hex_expected == hex_computed, \
            f"{cat}: hex mismatch {hex_expected} != {hex_computed}"

    # Check RGB 0-1 to RGB 255 conversion
    for cat in categories:
        rgb01 = CATEGORY_COLORS_RGB_01[cat]
        rgb255_expected = CATEGORY_COLORS_RGB_255[cat]
        rgb255_computed = rgb_01_to_255(rgb01)
        assert rgb255_expected == rgb255_computed, \
            f"{cat}: RGB255 mismatch {rgb255_expected} != {rgb255_computed}"


# Run validation on module import
_validate_colors()
