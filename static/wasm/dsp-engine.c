extern double sin(double);
extern double cos(double);
extern double exp(double);
#define TWO_PI 6.283185307179586476925286766559
int generate_signal(int type, int domain, double start, double end, double step, double amplitude, double frequency, double phase, double offset, double rate, double origin, double *x, double *y, int capacity) {
 if (capacity < 1 || step <= 0.0 || end < start) return -1;
 int count=(int)((end-start)/step+0.5)+1; if(count<1||count>capacity)return -2;
 for(int i=0;i<count;i++){double t=start+(double)i*step,relative=t-origin,value=0.0;
  switch(type){
   case 0:{double d=t-origin;if(d<0.0)d=-d;value=d<=step*0.5?amplitude:0.0;break;}
   case 1:value=t>=origin?amplitude:0.0;break;
   case 2:value=t>=origin?amplitude*relative:0.0;break;
   case 3:value=offset+amplitude*sin(TWO_PI*frequency*relative+phase);break;
   case 4:value=offset+amplitude*cos(TWO_PI*frequency*relative+phase);break;
   case 5:value=offset+amplitude*exp(rate*relative);break;
   case 6:value=sin(TWO_PI*frequency*relative+phase)>=0.0?amplitude:-amplitude;break;
   default:return -3;
  } x[i]=domain==1?start+(double)i:t;y[i]=value;
 } return count;
}
// Generates one block; JavaScript retains the sample clock and phase between blocks.
int generate_sine_batch(double amplitude,double frequency,double sample_rate,double phase,double *output,int count){
 if(count<1||count>4096||sample_rate<=0.0||frequency<0.0||frequency>=sample_rate*0.5)return -1;
 for(int i=0;i<count;i++)output[i]=amplitude*sin(phase+TWO_PI*frequency*(double)i/sample_rate);
 return count;
}
void scale_amplitude(const double *input,double *output,int count,double factor){for(int i=0;i<count;i++)output[i]=input[i]*factor;}
void shift_amplitude(const double *input,double *output,int count,double offset){for(int i=0;i<count;i++)output[i]=input[i]+offset;}
void binary_operation(const double *a,const double *b,double *output,int count,int operation){
 for(int i=0;i<count;i++){if(operation==0)output[i]=a[i]+b[i];else if(operation==1)output[i]=a[i]-b[i];else output[i]=a[i]*b[i];}
}
void shift_time(const double *input_x,const double *input_y,double *output_x,double *output_y,int count,double amount){
 for(int i=0;i<count;i++){output_x[i]=input_x[i]+amount;output_y[i]=input_y[i];}
}
void reverse_time(const double *input_x,const double *input_y,double *output_x,double *output_y,int count){
 for(int i=0;i<count;i++){output_x[i]=-input_x[count-1-i];output_y[i]=input_y[count-1-i];}
}
int fir_lowpass(const double *input,double *output,int count,double cutoff,double sample_rate,int taps){
 if(count<1||taps<3||taps>501||(taps%2)==0||cutoff<=0.0||sample_rate<=0.0||cutoff>=sample_rate*0.5)return -1;
 int middle=taps/2;double coefficients[501],sum=0.0;
 for(int i=0;i<taps;i++){int n=i-middle;double ideal=n==0?2.0*cutoff/sample_rate:sin(TWO_PI*cutoff*n/sample_rate)/(3.14159265358979323846*n);
  double window=0.54-0.46*cos(TWO_PI*i/(taps-1));coefficients[i]=ideal*window;sum+=coefficients[i];}
 for(int i=0;i<taps;i++)coefficients[i]/=sum;
 for(int i=0;i<count;i++){double value=0.0;for(int j=0;j<taps;j++){int source=i-(j-middle);if(source>=0&&source<count)value+=input[source]*coefficients[j];}output[i]=value;}
 return count;
}
