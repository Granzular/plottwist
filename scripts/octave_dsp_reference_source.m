% Independent Octave signal-package reference for the DSP code-generation slice.
fs = 1000;
input_signal = [1 0 0 0 0 0 0 0];
[b, a] = butter(3, 0.2);
filtered_signal = filter(b, a, input_signal);
[frequency_response, frequency_axis] = freqz(b, a, 32, fs);
spectrum = fft(input_signal);
reconstructed_signal = ifft(spectrum);
[impulse_response, impulse_samples] = impz(b, a, 16);
