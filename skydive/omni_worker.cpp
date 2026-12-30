#include "llama.h"
#include "ggml-cpu.h"
#include "vision.h"
#include <iostream>
#include <fstream>
#include <vector>
#include <string>
#include <algorithm>
#include <stdexcept>

bool omni_image_embed_make_chunks_with_filename(vision_ctx*, int, std::string, std::vector<std::vector<float>>&);

int main(int argc, char **argv) {
    if (argc != 3) return 1;
    ggml_backend_load_all();
    auto mp = llama_model_default_params();
    llama_model_tensor_buft_override overrides[] = {
        {R"(\.ffn_(up|down|gate|gate_up)_(ch|)exps)", ggml_backend_cpu_buffer_type()}, {nullptr,nullptr}};
    mp.tensor_buft_overrides = overrides;
    mp.n_gpu_layers = 99;
    auto model = llama_model_load_from_file(argv[1],mp);
    if (!model) return 2;
    auto vocab = llama_model_get_vocab(model);
    auto cp = llama_context_default_params();
    cp.n_ctx = 8192;
    cp.n_threads = cp.n_threads_batch = 8;
    cp.n_batch = 256;
    cp.n_ubatch = 128;
    cp.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_ENABLED;
    cp.type_k = cp.type_v = GGML_TYPE_Q8_0;
    auto ctx = llama_init_from_model(model,cp);
    if (!ctx) return 3;
    auto vision = vision_init(argv[2], {true, GGML_LOG_LEVEL_ERROR, nullptr, 0});
    if (!vision) return 4;
    std::string line;
    while (std::getline(std::cin,line) && line=="infer") {
        llama_memory_clear(llama_get_memory(ctx),true);
        int past = 0;
        auto feed = [&](const std::string &s, bool bos=false) {
            std::vector<llama_token> ids(6000);
            int n=llama_tokenize(vocab,s.data(),(int)s.size(),ids.data(),(int)ids.size(),bos,true);
            if (n<=0 || past+n>7900) throw std::runtime_error("context limit");
            for (int i=0;i<n;i+=256) {
                if (llama_decode(ctx,llama_batch_get_one(ids.data()+i,std::min(256,n-i)))) throw std::runtime_error("text decode");
            }
            past+=n;
        };
        std::ifstream input("prompt.txt",std::ios::binary);
        std::string prompt((std::istreambuf_iterator<char>(input)),{});
        std::vector<std::vector<float>> chunks;
        if (prompt.empty() || !omni_image_embed_make_chunks_with_filename(vision,8,"screen.jpg",chunks) || chunks.empty()) return 5;
        feed("<|im_start|>user\n",true);
        for (size_t i=0;i<chunks.size();++i) {
            feed(i ? "<slice>" : "<image>");
            int dim=llama_model_n_embd(model);
            if (chunks[i].size()%dim) return 6;
            int count=(int)chunks[i].size()/dim;
            if (past+count>7900) return 7;
            for (int j=0;j<count;j+=256) {
                llama_batch batch{};
                batch.n_tokens=std::min(256,count-j);
                batch.embd=chunks[i].data()+j*dim;
                int dims=llama_n_pos_per_embd(model);
                std::vector<llama_pos> pos(dims*batch.n_tokens);
                for (int k=0;k<(int)pos.size();k++) pos[k]=past+k%batch.n_tokens;
                batch.pos=pos.data();
                if (llama_decode(ctx,batch)) return 8;
                past+=batch.n_tokens;
            }
            feed(i ? "</slice>" : "</image>");
        }
        feed("\n"+prompt+"<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n");
        auto sampler=llama_sampler_init_greedy();
        std::string result;
        for (int i=0;i<192;i++) {
            auto tok=llama_sampler_sample(sampler,ctx,-1);
            if (llama_vocab_is_eog(vocab,tok)) break;
            char buf[2048];
            int n=llama_token_to_piece(vocab,tok,buf,sizeof(buf),0,true);
            if (n<0) return 9;
            result.append(buf,n);
            if (llama_decode(ctx,llama_batch_get_one(&tok,1))) return 10;
        }
        llama_sampler_free(sampler);
        std::ofstream("answer.txt",std::ios::binary)<<result;
        std::cout<<"\nSKYDIVE_READY"<<std::endl;
    }
    vision_free(vision);
    llama_free(ctx);
    llama_model_free(model);
}
