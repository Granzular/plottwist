% Independent Octave signal-package reference for the DSP code-generation slice.
fs = 1000;
input_signal = [1 0 0 0 0 0 0 0];
[b, a] = butter(3, 0.2);
filtered_signal = filter(b, a, input_signal);
[frequency_response, frequency_axis] = freqz(b, a, 32, fs);
spectrum = fft(input_signal);
reconstructed_signal = ifft(spectrum);
[impulse_response, impulse_samples] = impz(b, a, 16);
 [z_roots, p_roots, gain] = tf2zp(b, a);
peak_pole = max(abs(p_roots));
is_stable = all(abs(p_roots) < 1);
