package reader
import "io"
func ReadAll(r io.Reader) ([]byte, error) {
    var out []byte
    buf := make([]byte, 64)
    for {
        n, err := r.Read(buf)
        if err != nil {
            if err == io.EOF { return out, nil }
            return out, err
        }
        out = append(out, buf[:n]...)
    }
}
