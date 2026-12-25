package main

import (
	"embed"
	"flag"
	"fmt"
	"log"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
)

//go:embed all:web
var webFS embed.FS

func stateDir() string {
	if v := os.Getenv("SUPERTWEAKER_STATE"); v != "" {
		return v
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return filepath.Join(os.TempDir(), "supertweaker-v2")
	}
	return filepath.Join(home, ".local", "state", "supertweaker", "v2")
}

func openBrowser(url string) {
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "windows":
		cmd = exec.Command("rundll32", "url.dll,FileProtocolHandler", url)
	case "darwin":
		cmd = exec.Command("open", url)
	default:
		cmd = exec.Command("xdg-open", url)
	}
	_ = cmd.Start()
}

func main() {
	addr := flag.String("addr", "127.0.0.1:17890", "listen address")
	noBrowser := flag.Bool("no-browser", false, "do not open a browser window")
	previewOS := flag.String("os", "", "preview catalogs for windows|linux|macos")
	flag.Parse()

	catalog, err := LoadCatalogs()
	if err != nil {
		log.Fatal(err)
	}
	store, err := NewStore(stateDir())
	if err != nil {
		log.Fatal(err)
	}
	engine := NewEngine(catalog, store)
	srv := &Server{Catalog: catalog, Engine: engine, Store: store, Preview: *previewOS}
	listen := sanitizeAddr(*addr)
	url := "http://" + listen
	fmt.Printf("SuperTweaker 2.0 — %s (%d windows / %d linux / %d macos tweaks)\n", url, len(catalog.ByOS["windows"]), len(catalog.ByOS["linux"]), len(catalog.ByOS["macos"]))
	if !*noBrowser {
		openBrowser(url)
	}
	if err := http.ListenAndServe(listen, srv.routes()); err != nil {
		log.Fatal(err)
	}
}
