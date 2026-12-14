// Extracted from Skyline palette.go and ansi.go. Themes are provided by the profile.
// Package render draws a city.Scene as ANSI text or an animated SVG.
package render

import (
	"fmt"

	"github.com/pinkpixel-dev/skyline/internal/city"
)

// Theme is a full city palette. Both renderers read from it, so the terminal
// and SVG versions of a theme always match.
type Theme struct {
	Name    string
	Sky     string
	Star    string
	StarHot string // bright ✦ stars
	Roof    string
	Antenna string
	Street  string
	Label   string
	Text    string
	Shades  [2]string // alternating building backgrounds
	Windows [5]string // dark window, then GitHub levels 1-4
}

func (t Theme) fg(c city.Cell) string {
	switch c.Kind {
	case city.Star:
		if c.Rune == '✦' {
			return t.StarHot
		}
		return t.Star
	case city.Antenna:
		return t.Antenna
	case city.Roof:
		return t.Roof
	case city.Window:
		return t.Windows[c.Level]
	case city.Street:
		return t.Street
	case city.Label:
		return t.Label
	}
	return t.Text
}

// bg returns the background color for a cell.
func (t Theme) bg(c city.Cell) string {
	if c.Shade >= 0 {
		return t.Shades[c.Shade]
	}
	return t.Sky
}
func commas(n int) string {
	s := fmt.Sprint(n)
	for i := len(s) - 3; i > 0; i -= 3 {
		s = s[:i] + "," + s[i:]
	}
	return s
}
