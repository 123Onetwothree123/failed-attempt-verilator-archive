module t(
  input clock,
  input reset,
  input we,
  input [1:0] wmask,
  input [3:0] addr,
  input [15:0] din,
  output [15:0] dout
);
  reg [15:0] mem [0:15];
  integer i;
  always @(posedge clock) begin
    if (we) begin
      for (i=0;i<2;i=i+1) begin
        if (wmask[i]) begin
          mem[addr][i*8 +: 8] <= din[i*8 +: 8];
        end
      end
    end
  end
  assign dout = mem[addr];
endmodule
