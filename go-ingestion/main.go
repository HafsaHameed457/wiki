package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"
	"strings"
	"time"
)

var (
	streamURL   = "https://stream.wikimedia.org/v2/stream/recentchange"
	ingestURL   = "http://localhost:8000/ingest"
	userAgent   = "WikiPulse-Go-Ingestion/0.1 (take-home assessment)"
	reconnect   = 5 * time.Second
	readTimeout = 30 * time.Second
	forwardEvery = 500          // throttle: only forward 1 in N events (very heavy)
	forwardDelay = 60 * time.Second // send at most once per minute
	maxBackoff   = 30 * time.Second
)

func main() {
	log.SetFlags(log.LstdFlags | log.Lmicroseconds)
	log.Println("WikiPulse Go ingestion service starting")

	if v := os.Getenv("WIKIPULSE_STREAM_URL"); v != "" {
		streamURL = v
	}
	if v := os.Getenv("WIKIPULSE_INGEST_URL"); v != "" {
		ingestURL = v
	}
	if v := os.Getenv("WIKIPULSE_FORWARD_EVERY"); v != "" {
		fmt.Sscanf(v, "%d", &forwardEvery)
	}
	if v := os.Getenv("WIKIPULSE_FORWARD_DELAY"); v != "" {
		if d, err := time.ParseDuration(v); err == nil {
			forwardDelay = d
		}
	}

	ctx := context.Background()
	for {
		if err := runStream(ctx); err != nil && err != context.Canceled {
			log.Printf("stream error: %v; reconnecting in %s", err, reconnect)
			select {
			case <-ctx.Done():
				return
			case <-time.After(reconnect):
			}
			continue
		}
		return
	}
}

// runStream connects to the Wikimedia SSE stream and forwards each event to
// the FastAPI back end's /ingest endpoint. It blocks until the stream ends
// or the context is canceled.
func runStream(ctx context.Context) error {
	req, err := http.NewRequestWithContext(ctx, "GET", streamURL, nil)
	if err != nil {
		return fmt.Errorf("building request: %w", err)
	}
	req.Header.Set("User-Agent", userAgent)
	req.Header.Set("Accept", "text/event-stream")
	req.Header.Set("Cache-Control", "no-cache")

	client := &http.Client{Timeout: 0} // no overall timeout; we manage reads
	resp, err := client.Do(req)
	if err != nil {
		return fmt.Errorf("connecting to stream: %w", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("stream returned status %d", resp.StatusCode)
	}

	log.Println("connected to Wikimedia recent-change stream")

	reader := bufio.NewReader(resp.Body)
	count := 0
	backoff := 1 * time.Second
	consecutiveFailures := 0

	for {
		select {
		case <-ctx.Done():
			return context.Canceled
		default:
		}

		line, err := reader.ReadString('\n')
		if err != nil {
			if err == io.EOF || strings.Contains(err.Error(), "use of closed") {
				return io.ErrUnexpectedEOF
			}
			return fmt.Errorf("reading stream line: %w", err)
		}

		line = strings.TrimSpace(line)
		if !strings.HasPrefix(line, "data:") {
			continue
		}
		payload := strings.TrimPrefix(line, "data:")
		payload = strings.TrimSpace(payload)
		if payload == "" {
			continue
		}

		var event map[string]interface{}
		if err := json.Unmarshal([]byte(payload), &event); err != nil {
			// Skip malformed lines (the stream can contain heartbeats/garbage).
			continue
		}

		// Throttle: only forward every forwardEvery-th event so we don't
		// overwhelm the back end (especially on Render's 512 MB free tier).
		count++
		if count%forwardEvery != 0 {
			continue
		}

		if err := forwardEvent(ctx, event); err != nil {
			consecutiveFailures++
			if consecutiveFailures%10 == 1 {
				// Only log every 10th failure to avoid log spam.
				log.Printf("failed to forward event (backing off %s): %v", backoff, err)
			}
			// Exponential backoff on repeated failures.
			select {
			case <-ctx.Done():
				return context.Canceled
			case <-time.After(backoff):
			}
			if backoff < maxBackoff {
				backoff *= 2
			}
			continue
		}
		consecutiveFailures = 0
		backoff = 1 * time.Second

		// Small delay between successful forwards to avoid overwhelming the back end.
		select {
		case <-ctx.Done():
			return context.Canceled
		case <-time.After(forwardDelay):
		}
	}
}

// forwardEvent POSTs a single edit event to the back end /ingest endpoint.
func forwardEvent(ctx context.Context, event map[string]interface{}) error {
	body, err := json.Marshal(event)
	if err != nil {
		return fmt.Errorf("marshalling event: %w", err)
	}

	req, err := http.NewRequestWithContext(ctx, "POST", ingestURL, bytes.NewReader(body))
	if err != nil {
		return fmt.Errorf("building ingest request: %w", err)
	}
	req.Header.Set("Content-Type", "application/json")

	client := &http.Client{Timeout: 10 * time.Second}
	resp, err := client.Do(req)
	if err != nil {
		return fmt.Errorf("POST %s: %w", ingestURL, err)
	}
	defer resp.Body.Close()

	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		io.Copy(io.Discard, resp.Body)
		return fmt.Errorf("ingest returned status %d", resp.StatusCode)
	}
	io.Copy(io.Discard, resp.Body)
	return nil
}
