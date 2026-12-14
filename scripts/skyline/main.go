package main

import (
	"encoding/json"
	"fmt"
	"github.com/pinkpixel-dev/skyline/internal/city"
	"github.com/pinkpixel-dev/skyline/internal/github"
	"github.com/pinkpixel-dev/skyline/internal/render"
	"os"
)

func main() {
	var input struct {
		Calendar github.Calendar
		Light    bool
	}
	if err := json.NewDecoder(os.Stdin).Decode(&input); err != nil {
		panic(err)
	}
	p := render.Theme{Sky: "#0d1117", Star: "#586574", StarHot: "#c9d1d9", Roof: "#ffba18", Antenna: "#9bd5ff", Street: "#9bd5ff", Label: "#8b98a6", Text: "#e6edf3",
		Shades: [2]string{"#161b22", "#212832"}, Windows: [5]string{"#384353", "#d69720", "#9bd5ff", "#f0f6fc", "#ffba18"}}
	if input.Light {
		p = render.Theme{Sky: "#f6f8fa", Star: "#a5b1bf", StarHot: "#45576b", Roof: "#273649", Antenna: "#0969da", Street: "#0969da", Label: "#57606a", Text: "#1f2328",
			Shades: [2]string{"#e6ecf2", "#d6dfe9"}, Windows: [5]string{"#b0bdca", "#97600a", "#b45309", "#0969da", "#0a3069"}}
	}
	fmt.Print(render.SVG(city.Build(&input.Calendar, city.Options{Height: 14, Weeks: 53}), p))
}
