package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"sync"
	"time"
)

type LedgerEntry struct {
	ID         string    `json:"id"`
	OS         string    `json:"os"`
	AppliedAt  time.Time `json:"applied_at"`
	WasApplied bool      `json:"was_applied"`
	Apply      string    `json:"apply"`
	Restore    string    `json:"restore"`
}

type Ledger struct {
	Entries []LedgerEntry `json:"entries"`
}

type PriorState struct {
	ID            string `json:"id"`
	Applied       bool   `json:"applied"`
	PreviousValue string `json:"previousValue"`
	CheckOutput   string `json:"check_output,omitempty"`
	Existed       bool   `json:"existed"`
}

type Snapshot struct {
	ID           string       `json:"id"`
	NameEN       string       `json:"name_en"`
	NameRU       string       `json:"name_ru"`
	CreatedAt    time.Time    `json:"created_at"`
	TweakIDs     []string     `json:"tweak_ids"`
	Prior        []PriorState `json:"prior,omitempty"`
	Protected    bool         `json:"protected"`
	RestorePoint bool         `json:"restore_point"`
	Reason       string       `json:"reason"`
}

type SnapshotFile struct {
	Snapshots []Snapshot `json:"snapshots"`
}

type Store struct {
	mu           sync.Mutex
	path         string
	snapshotPath string
	dir          string
}

func NewStore(dir string) (*Store, error) {
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return nil, err
	}
	s := &Store{
		path:         filepath.Join(dir, "ledger.json"),
		snapshotPath: filepath.Join(dir, "snapshots.json"),
		dir:          dir,
	}
	if err := s.ensureBaseline(); err != nil {
		return nil, err
	}
	return s, nil
}

func (s *Store) Dir() string { return s.dir }

func (s *Store) Load() (Ledger, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.loadLocked()
}

func (s *Store) loadLocked() (Ledger, error) {
	var ledger Ledger
	raw, err := os.ReadFile(s.path)
	if err != nil {
		if os.IsNotExist(err) {
			return Ledger{Entries: []LedgerEntry{}}, nil
		}
		return ledger, err
	}
	if len(raw) == 0 {
		return Ledger{Entries: []LedgerEntry{}}, nil
	}
	if err := json.Unmarshal(raw, &ledger); err != nil {
		return ledger, err
	}
	if ledger.Entries == nil {
		ledger.Entries = []LedgerEntry{}
	}
	return ledger, nil
}

func (s *Store) saveLocked(ledger Ledger) error {
	raw, err := json.MarshalIndent(ledger, "", "  ")
	if err != nil {
		return err
	}
	tmp := s.path + ".tmp"
	if err := os.WriteFile(tmp, raw, 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, s.path)
}

func (s *Store) Record(entry LedgerEntry) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	ledger, err := s.loadLocked()
	if err != nil {
		return err
	}
	filtered := ledger.Entries[:0]
	for _, e := range ledger.Entries {
		if e.ID != entry.ID {
			filtered = append(filtered, e)
		}
	}
	ledger.Entries = append(filtered, entry)
	return s.saveLocked(ledger)
}

func (s *Store) Remove(id string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	ledger, err := s.loadLocked()
	if err != nil {
		return err
	}
	filtered := ledger.Entries[:0]
	for _, e := range ledger.Entries {
		if e.ID != id {
			filtered = append(filtered, e)
		}
	}
	ledger.Entries = filtered
	return s.saveLocked(ledger)
}

func (s *Store) AppliedIDs() (map[string]bool, error) {
	ledger, err := s.Load()
	if err != nil {
		return nil, err
	}
	out := map[string]bool{}
	for _, e := range ledger.Entries {
		out[e.ID] = true
	}
	return out, nil
}

func (s *Store) ensureBaseline() error {
	s.mu.Lock()
	defer s.mu.Unlock()
	file, err := s.loadSnapshotsLocked()
	if err != nil {
		return err
	}
	for _, snap := range file.Snapshots {
		if snap.Protected {
			return nil
		}
	}
	file.Snapshots = append([]Snapshot{{
		ID:        "baseline",
		NameEN:    "Baseline (first launch)",
		NameRU:    "Baseline (первый запуск)",
		CreatedAt: time.Now().UTC(),
		TweakIDs:  []string{},
		Protected: true,
		Reason:    "baseline",
	}}, file.Snapshots...)
	return s.saveSnapshotsLocked(file)
}

func (s *Store) loadSnapshotsLocked() (SnapshotFile, error) {
	var file SnapshotFile
	raw, err := os.ReadFile(s.snapshotPath)
	if err != nil {
		if os.IsNotExist(err) {
			return SnapshotFile{Snapshots: []Snapshot{}}, nil
		}
		return file, err
	}
	if len(raw) == 0 {
		return SnapshotFile{Snapshots: []Snapshot{}}, nil
	}
	if err := json.Unmarshal(raw, &file); err != nil {
		return file, err
	}
	if file.Snapshots == nil {
		file.Snapshots = []Snapshot{}
	}
	return file, nil
}

func (s *Store) saveSnapshotsLocked(file SnapshotFile) error {
	raw, err := json.MarshalIndent(file, "", "  ")
	if err != nil {
		return err
	}
	tmp := s.snapshotPath + ".tmp"
	if err := os.WriteFile(tmp, raw, 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, s.snapshotPath)
}

func (s *Store) ListSnapshots() ([]Snapshot, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	file, err := s.loadSnapshotsLocked()
	if err != nil {
		return nil, err
	}
	return file.Snapshots, nil
}

func (s *Store) CreateSnapshot(nameEN, nameRU, reason string) (Snapshot, error) {
	return s.CreateSnapshotWithPrior(nameEN, nameRU, reason, nil)
}

func (s *Store) CreateSnapshotWithPrior(nameEN, nameRU, reason string, prior []PriorState) (Snapshot, error) {
	idsMap, err := s.AppliedIDs()
	if err != nil {
		return Snapshot{}, err
	}
	ids := make([]string, 0, len(idsMap))
	for id := range idsMap {
		ids = append(ids, id)
	}
	snap := Snapshot{
		ID:        "snap-" + time.Now().UTC().Format("20060102-150405.000"),
		NameEN:    nameEN,
		NameRU:    nameRU,
		CreatedAt: time.Now().UTC(),
		TweakIDs:  ids,
		Prior:     prior,
		Reason:    reason,
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	file, err := s.loadSnapshotsLocked()
	if err != nil {
		return Snapshot{}, err
	}
	file.Snapshots = append([]Snapshot{snap}, file.Snapshots...)
	return snap, s.saveSnapshotsLocked(file)
}

func (s *Store) DeleteSnapshot(id string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	file, err := s.loadSnapshotsLocked()
	if err != nil {
		return err
	}
	found := false
	out := file.Snapshots[:0]
	for _, snap := range file.Snapshots {
		if snap.ID == id {
			found = true
			if snap.Protected {
				return os.ErrPermission
			}
			continue
		}
		out = append(out, snap)
	}
	if !found {
		return os.ErrNotExist
	}
	file.Snapshots = out
	return s.saveSnapshotsLocked(file)
}

func (s *Store) GetSnapshot(id string) (Snapshot, bool, error) {
	snaps, err := s.ListSnapshots()
	if err != nil {
		return Snapshot{}, false, err
	}
	for _, snap := range snaps {
		if snap.ID == id {
			return snap, true, nil
		}
	}
	return Snapshot{}, false, nil
}
